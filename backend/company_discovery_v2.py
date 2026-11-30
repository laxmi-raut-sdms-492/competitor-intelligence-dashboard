"""
Company Discovery Module

Finds company websites for a location + company type.
Search order:
  1. Serper (Google Maps "places" + normal Google search) when SERPER_API_KEY is set
  2. DuckDuckGo as a free backup when Serper is missing or fails
"""

import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import List, Dict, Set, Optional, Tuple
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
import tldextract
from dotenv import load_dotenv
from agents.ai_finder import check_matches
from agents.site_crawler import find_service_links
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging

load_dotenv(Path(__file__).resolve().parent / ".env")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SERPER_BASE_URL = "https://google.serper.dev"

# Titles that mean "this is a list article / directory", not a company site
# e.g. "Top 10 ...", "15 Best ...", "50+ AI startups", "Best AI companies in Pune", "List of ..."
# A company's own title like "Acme - Best AI agency in Pune" (singular) is NOT treated as a list.
_PLURAL = r'(companies|agencies|firms|startups|developers|providers)'
LIST_TITLE_PATTERN = re.compile(
    r'\b(top|best)\s+\d+'
    r'|\b\d+\+?\s+(top|best|leading)\b'
    r'|\b\d+\+?\s+(\S+\s+){0,5}' + _PLURAL + r'\b'
    r'|\b(top|best|leading)\s+(\S+\s+){0,5}' + _PLURAL + r'\b'
    r'|\blist of\b',
    re.IGNORECASE
)


class SearchError(Exception):
    """A search provider failed with a reason we can show to the user."""


class CompanyDiscoveryV2:
    def __init__(self):
        self._sessions: Dict[str, Dict] = {}       # search_id -> candidates kept for "Load more"
        self._sessions_lock = threading.Lock()
        # Compared against the registered domain exactly (e.g. "clutch.co")
        self.blacklist_domains = {
            # Social / jobs / Q&A
            'linkedin.com', 'facebook.com', 'instagram.com', 'youtube.com', 'twitter.com',
            'x.com', 'pinterest.com', 'github.com', 'medium.com', 'quora.com', 'reddit.com',
            'stackoverflow.com', 'glassdoor.com', 'glassdoor.co.in', 'ambitionbox.com',
            'indeed.com', 'naukri.com', 'wellfound.com', 'angel.co',
            # Freelance marketplaces
            'upwork.com', 'freelancer.com', 'fiverr.com', 'toptal.com',
            # Directories / review / ranking sites
            'clutch.co', 'goodfirms.co', 'justdial.com', 'sulekha.com', 'yelp.com',
            'designrush.com', 'sortlist.com', 'themanifest.com', 'techbehemoths.com',
            'selectedfirms.co', 'topdevelopers.co', 'appfutura.com', 'mobileappdaily.com',
            'g2.com', 'capterra.com', 'trustpilot.com', 'builtin.com', 'f6s.com',
            'indiamart.com', 'tradeindia.com', 'zaubacorp.com', 'tofler.in',
            # Company databases
            'crunchbase.com', 'tracxn.com', 'zoominfo.com', 'owler.com', 'pitchbook.com',
            'dnb.com', 'apollo.io', 'ycombinator.com',
            # News / blogs / reference
            'wikipedia.org', 'yourstory.com', 'inc42.com', 'vccircle.com', 'moneycontrol.com',
            'indiatimes.com', 'economictimes.com', 'forbes.com', 'blogspot.com', 'wordpress.com',
            # Search engines / maps
            'google.com', 'bing.com', 'duckduckgo.com', 'yahoo.com',
        }
        # Government / education sites are never competitor companies
        self.blocked_suffix_parts = {'gov', 'edu', 'ac', 'mil'}

        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })

        self.tech_keywords = [
            'Python', 'JavaScript', 'React', 'Angular', 'Vue.js', 'Node.js',
            'Django', 'Flask', 'Java', 'AWS', 'Azure', 'GCP',
            'Docker', 'Kubernetes', 'TensorFlow', 'PyTorch',
            'MongoDB', 'PostgreSQL', 'MySQL', 'Redis', 'Git'
        ]

    # ------------------------------------------------------------------ #
    # Main entry point
    # ------------------------------------------------------------------ #
    # Companies shown per batch ("Load more" fetches the next batch)
    BATCH_SIZE = 10
    # Websites opened per batch: a few extra, since some fail to open or are removed by the AI check
    OPEN_PER_ROUND = 14
    SEARCH_TTL = 3600   # a search's candidate list is kept for 1 hour for "Load more"

    def discover(self, location: str, company_type: str) -> Dict:
        """Search once, rank all candidates, then return the first batch.
        The rest are kept (by search_id) so load_more() needs no new Google searches."""
        logger.info(f"🔍 Searching for {company_type} companies in {location}")
        warnings: List[str] = []

        urls, found_info, engine = self._search_all(location, company_type, warnings)
        logger.info(f"🌐 Found {len(urls)} unique URLs using {engine}")

        valid_urls = self._filter_urls(urls)
        logger.info(f"✅ {len(valid_urls)} valid domains")

        # Best candidates first (Google Maps rating + reviews, then Google's order),
        # so the first batch holds the most relevant companies
        candidates = self._rank_candidates(valid_urls, found_info)

        search_id = uuid.uuid4().hex
        session = {"location": location, "company_type": company_type, "candidates": candidates,
                   "found_info": found_info, "next": 0, "engine": engine, "created": time.time()}
        with self._sessions_lock:
            self._expire_sessions()
            self._sessions[search_id] = session

        result = self._next_batch(session)
        result.update({"search_id": search_id, "search_engine": engine, "warnings": warnings})

        if not result["companies"] and not result["has_more"]:
            if not urls:
                result["error"] = "The search returned no results. " + (warnings[-1] if warnings else "Try different search terms.")
            elif not valid_urls:
                result["error"] = "The search only found list articles and directory sites, not company websites. Try different search terms."
            else:
                result["error"] = "Found some websites, but none of them could be opened or matched. Try different search terms."
        return result

    def load_more(self, search_id: str) -> Dict:
        """The next batch of an earlier search (no new Google searches)."""
        with self._sessions_lock:
            self._expire_sessions()
            session = self._sessions.get(search_id)
        if not session:
            return {"companies": [], "has_more": False,
                    "error": "This search has expired. Please search again."}
        result = self._next_batch(session)
        result["search_engine"] = session["engine"]
        return result

    def _next_batch(self, session: Dict) -> Dict:
        """Open the next candidates until BATCH_SIZE companies pass, or candidates run out (max 2 rounds)."""
        # Companies already checked in the previous batch (beyond its size) come first
        ready = session.get("ready", [])
        companies, session["ready"] = ready[:self.BATCH_SIZE], ready[self.BATCH_SIZE:]
        removed = 0
        for _ in range(2):
            if len(companies) >= self.BATCH_SIZE or session["next"] >= len(session["candidates"]):
                break
            need = self.BATCH_SIZE - len(companies)
            take = max(need + 4, self.OPEN_PER_ROUND if not companies else need + 4)
            urls = session["candidates"][session["next"]:session["next"] + take]
            session["next"] += len(urls)

            opened = self._scrape_companies(urls, session["company_type"], session["found_info"])
            opened = self._rank_companies(opened)
            check_matches(session["company_type"], session["location"], opened)
            removed += sum(1 for c in opened if c['match'] is False)
            companies += [c for c in opened if c['match'] is not False]

        # Anything beyond the batch size is kept for the next "Load more"
        session["ready"] = companies[self.BATCH_SIZE:] + session["ready"]
        companies = companies[:self.BATCH_SIZE]

        has_more = session["next"] < len(session["candidates"]) or bool(session.get("ready"))
        return {
            "companies": companies,
            "removed_count": removed,
            "has_more": has_more,
            "total_candidates": len(session["candidates"]),
            "error": None,
        }

    def _rank_candidates(self, urls: List[str], found_info: Dict[str, Dict]) -> List[str]:
        """Order websites before opening them, using only what Google returned."""
        rows = []
        for url in urls:
            info = found_info.get(url, {})
            place = info.get("maps") or {}
            rows.append({"website": url, "source": "google_maps" if place else "web_search",
                         "rating": place.get("rating"), "reviews": place.get("reviews", 0),
                         "google_rank": info.get("google_rank")})
        return [r["website"] for r in self._rank_companies(rows)]

    def _expire_sessions(self):
        now = time.time()
        for key in [k for k, v in self._sessions.items() if now - v["created"] > self.SEARCH_TTL]:
            del self._sessions[key]

    # ------------------------------------------------------------------ #
    # Searching
    # ------------------------------------------------------------------ #
    def _search_all(self, location: str, company_type: str,
                    warnings: List[str]) -> Tuple[Set[str], Dict[str, Dict], str]:
        """Try Serper first, fall back to DuckDuckGo."""
        main_city = location.split(',')[0].strip()
        api_key = os.getenv("SERPER_API_KEY", "").strip()

        if api_key:
            try:
                urls, found_info = self._search_serper(api_key, main_city, company_type)
                if urls:
                    return urls, found_info, "serper"
                warnings.append("Google search (Serper) found nothing, so the free backup search was used.")
            except SearchError as e:
                warnings.append(f"{e} The free backup search was used instead, so results may be weaker.")
        else:
            warnings.append("No Serper key is set, so the free backup search was used. Results may be weaker.")

        try:
            urls, found_info = self._search_duckduckgo(main_city, company_type)
            return urls, found_info, "duckduckgo"
        except SearchError as e:
            warnings.append(str(e))
            return set(), {}, "duckduckgo"

    def _serper_post(self, api_key: str, endpoint: str, payload: Dict) -> Dict:
        try:
            resp = requests.post(
                f"{SERPER_BASE_URL}/{endpoint}",
                json=payload,
                headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                timeout=15,
            )
        except requests.RequestException:
            raise SearchError("Could not reach Google search (Serper).")
        if resp.status_code in (401, 403):
            raise SearchError("The Serper key was not accepted.")
        if resp.status_code == 429:
            raise SearchError("Serper search limit reached.")
        if resp.status_code == 400 and "credit" in resp.text.lower():
            raise SearchError("Serper has run out of credits.")
        if resp.status_code != 200:
            raise SearchError(f"Google search (Serper) failed (error {resp.status_code}).")
        return resp.json()

    def _search_serper(self, api_key: str, city: str,
                       company_type: str) -> Tuple[Set[str], Dict[str, Dict]]:
        """Google Maps places first, normal Google results to fill in. All calls run in parallel."""
        # "maps" gives the real company website; "places" gives google.com redirect links instead.
        # "maps" has no page 2, so two phrasings are used to get more businesses.
        calls = [
            ("maps", {"q": f"{company_type} companies in {city}"}),
            ("maps", {"q": f"{company_type} services in {city}"}),
            ("search", {"q": f"{company_type} companies {city}"}),
            ("search", {"q": f"{company_type} company {city} official website"}),
            ("search", {"q": f"{company_type} agency {city}"}),
            ("search", {"q": f"{company_type} services {city}"}),
        ]

        urls: Set[str] = set()
        found_info: Dict[str, Dict] = {}
        errors: List[SearchError] = []

        with ThreadPoolExecutor(max_workers=len(calls)) as executor:
            futures = {executor.submit(self._serper_post, api_key, ep, body): (i, ep)
                       for i, (ep, body) in enumerate(calls)}
            for future in as_completed(futures):
                query_index, endpoint = futures[future]
                try:
                    data = future.result()
                except SearchError as e:
                    errors.append(e)
                    continue

                if endpoint == "maps":
                    for place in data.get("places", []):
                        clean = self._clean_url(place.get("website", ""))
                        if clean:
                            urls.add(clean)
                            info = found_info.setdefault(clean, {})
                            if "maps" not in info:
                                info["maps"] = {
                                    "name": place.get("title", ""),
                                    "address": place.get("address", ""),
                                    "rating": place.get("rating"),
                                    "reviews": place.get("ratingCount") or 0,
                                    "category": place.get("type") or ", ".join((place.get("types") or [])[:2]),
                                }
                else:
                    for pos, result in enumerate(data.get("organic", []), start=1):
                        if self._is_list_article(result.get("title", "")):
                            continue
                        clean = self._clean_url(result.get("link", ""))
                        if clean:
                            urls.add(clean)
                            self._note_google_rank(found_info, clean, pos, query_index)

        # Every call failed: report the reason so we can fall back
        if errors and len(errors) == len(calls):
            raise errors[0]
        return urls, found_info

    @staticmethod
    def _note_google_rank(found_info: Dict[str, Dict], url: str, position: int, query_index: int):
        """Remember the best place Google showed this site (position first, then which search)."""
        info = found_info.setdefault(url, {})
        rank = (position, query_index)
        if "google_rank" not in info or rank < info["google_rank"]:
            info["google_rank"] = rank

    def _search_duckduckgo(self, city: str, company_type: str) -> Tuple[Set[str], Dict[str, Dict]]:
        """Free backup search. Runs one query at a time because DuckDuckGo blocks fast bursts."""
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS

        queries = [
            f'"{company_type}" companies "{city}"',
            f'{company_type} companies {city}',
            f'{company_type} company {city} official website',
            f'"{company_type}" agency {city}',
        ]

        urls: Set[str] = set()
        found_info: Dict[str, Dict] = {}
        failures = 0
        for query_index, query in enumerate(queries):
            try:
                with DDGS() as ddgs:
                    for pos, result in enumerate(ddgs.text(query, max_results=10), start=1):
                        if self._is_list_article(result.get('title', '')):
                            continue
                        clean = self._clean_url(result.get('href'))
                        if clean:
                            urls.add(clean)
                            self._note_google_rank(found_info, clean, pos, query_index)
                time.sleep(0.5)
            except Exception as e:
                failures += 1
                logger.warning(f"DuckDuckGo search failed for '{query}': {e}")

        if failures == len(queries):
            raise SearchError("The free search (DuckDuckGo) was blocked or is not responding. Wait a minute and try again.")
        return urls, found_info

    @staticmethod
    def _is_list_article(title: str) -> bool:
        return bool(title and LIST_TITLE_PATTERN.search(title))

    def _clean_url(self, url: str) -> Optional[str]:
        """Reduce a URL to scheme://host (the company's homepage)."""
        if not url:
            return None
        try:
            parsed = urlparse(url)
            if not parsed.scheme:
                parsed = urlparse('https://' + url)
            if parsed.scheme not in ('http', 'https') or not parsed.netloc:
                return None
            return f"{parsed.scheme}://{parsed.netloc}".rstrip('/')
        except Exception:
            return None

    def _filter_urls(self, urls: Set[str]) -> List[str]:
        """Drop directories, social sites, and government/education sites. Any country domain is allowed."""
        valid = []
        seen_domains = set()
        for url in urls:
            try:
                ext = tldextract.extract(url)
                if not ext.domain or not ext.suffix:
                    continue
                domain = f"{ext.domain}.{ext.suffix}".lower()

                if domain in self.blacklist_domains or domain in seen_domains:
                    continue
                if set(ext.suffix.lower().split('.')) & self.blocked_suffix_parts:
                    continue

                seen_domains.add(domain)
                valid.append(url)
            except Exception:
                continue
        return valid

    # ------------------------------------------------------------------ #
    # Scraping each company site
    # ------------------------------------------------------------------ #
    def _scrape_companies(self, urls: List[str], company_type: str,
                          found_info: Dict[str, Dict]) -> List[Dict]:
        companies = []
        keywords = self._get_keywords(company_type)

        with ThreadPoolExecutor(max_workers=15) as executor:     # open up to 15 websites at once
            futures = {
                executor.submit(self._scrape_one, url, keywords, found_info.get(url, {})): url
                for url in urls
            }

            for future in as_completed(futures):
                result = future.result()
                if result:
                    companies.append(result)

        return companies
    
    # A rating with few reviews is pulled toward BASELINE_RATING; around
    # REVIEWS_TO_TRUST reviews it counts about half, with many it counts fully.
    # e.g. 5.0 from 1 review -> 4.1, 4.8 from 69 reviews -> 4.7
    REVIEWS_TO_TRUST = 10
    BASELINE_RATING = 4.0

    def _rank_companies(self, companies: List[Dict]) -> List[Dict]:
        """Google Maps companies first, by rating adjusted for review count.
        Then companies found only in search, in the order Google showed them."""
        on_maps = [c for c in companies if c['source'] == 'google_maps']
        not_on_maps = [c for c in companies if c['source'] != 'google_maps']

        m, baseline = self.REVIEWS_TO_TRUST, self.BASELINE_RATING
        for c in on_maps:
            if c.get('rating') and c.get('reviews'):
                c['adjusted_rating'] = round((c['reviews'] * c['rating'] + m * baseline) / (c['reviews'] + m), 2)
            else:
                c['adjusted_rating'] = None

        # Rated companies first (best adjusted rating), then Maps companies with no rating yet
        on_maps.sort(key=lambda c: (c['adjusted_rating'] is None, -(c['adjusted_rating'] or 0), -c['reviews']))
        not_on_maps.sort(key=lambda c: c.get('google_rank') or (999, 999))

        ranked = on_maps + not_on_maps
        for c in ranked:
            c.pop('google_rank', None)
        return ranked

    def _get_keywords(self, company_type: str) -> List[str]:
        company_lower = company_type.lower()
        keywords = [company_lower]
        
        if 'ai' in company_lower:
            keywords.extend(['ai', 'artificial intelligence', 'machine learning'])
        if 'software' in company_lower:
            keywords.extend(['software', 'development'])
        if 'digital' in company_lower:
            keywords.extend(['digital', 'marketing', 'seo'])
        if 'web' in company_lower:
            keywords.extend(['web', 'development', 'design'])
        if 'mobile' in company_lower:
            keywords.extend(['mobile', 'app', 'ios', 'android'])
        
        return keywords
    
    def _scrape_one(self, url: str, keywords: List[str], info: Dict) -> Optional[Dict]:
        """Open the site to make sure it works and to list its services. Does not affect ranking."""
        try:
            response = self.session.get(url, timeout=5)      # slow sites are rarely useful
            if response.status_code != 200:
                return None
            
            soup = BeautifulSoup(response.text, 'html.parser')
            text = soup.get_text().lower()
            
            # Check if it's a company
            if not self._is_company(text):
                return None
            
            # Name: Google Maps listing name is cleaner than the page title
            place = info.get("maps")
            name = (place or {}).get("name") or self._get_name(soup, url)
            if name.strip().lower() in ('home', 'homepage', 'home page', 'welcome', 'index'):
                name = tldextract.extract(url).domain.capitalize()
            if not name or len(name) < 3:
                return None
            
            # Get services
            services = self._get_services(soup, text, keywords)
            
            # Get tech
            tech = self._get_tech(text)

            meta = soup.find('meta', attrs={'name': 'description'}) or soup.find('meta', property='og:description')
            
            return {
                'name': name,
                'website': url,
                'location': (place or {}).get('address') or '',
                'rating': (place or {}).get('rating'),
                'reviews': (place or {}).get('reviews', 0),
                'source': 'google_maps' if place else 'web_search',
                'category': (place or {}).get('category', ''),
                'page_title': soup.title.get_text(strip=True)[:150] if soup.title else '',
                'description': re.sub(r'\s+', ' ', meta.get('content', '')).strip()[:300] if meta else '',
                # The site's own Services menu (helps the AI match check)
                'menu_services': [label for _, label in find_service_links(soup, response.url)][:15],
                'google_rank': info.get('google_rank'),
                'services': services[:8],
                'technologies': tech[:8],
                'industries': self._get_industries(text),
                'clients': self._get_clients(text),
            }
            
        except Exception as e:
            return None
    
    def _is_company(self, text: str) -> bool:
        indicators = ['about', 'contact', 'services', 'team', 'portfolio']
        count = sum(1 for ind in indicators if ind in text)
        return count >= 1  # Lowered from 2 to 1
    
    def _get_name(self, soup: BeautifulSoup, url: str) -> str:
        og = soup.find('meta', property='og:site_name')
        if og and og.get('content'):
            return og['content'].strip()[:60]
        
        if soup.title and soup.title.string:
            title = soup.title.string.strip()
            for sep in ['|', '–', '—', '-']:
                if sep in title:
                    parts = title.split(sep)
                    for part in parts:
                        part = part.strip()
                        if len(part) > 2 and len(part) < 60:
                            return part
        
        ext = tldextract.extract(url)
        return ext.domain.capitalize()
    
    def _get_services(self, soup: BeautifulSoup, text: str, keywords: List[str]) -> List[str]:
        services = []
        
        # Look for service sections
        service_sections = soup.find_all(['div', 'section', 'ul'], 
                                        class_=re.compile(r'service|solution|offer|expertise', re.I))
        
        for section in service_sections:
            items = section.find_all(['h2', 'h3', 'h4', 'h5', 'li', 'strong'])
            for item in items:
                item_text = item.get_text(strip=True)
                if 5 < len(item_text) < 80:
                    # Check if it matches keywords or is a service name
                    if any(kw in item_text.lower() for kw in keywords) or 'development' in item_text.lower():
                        services.append(item_text)
        
        # If no services found, extract from text
        if not services:
            for keyword in keywords:
                pattern = rf'[^.]*{keyword}[^.]*\.'
                matches = re.findall(pattern, text, re.IGNORECASE)
                for match in matches[:2]:
                    clean = match.strip()
                    if 10 < len(clean) < 100:
                        services.append(clean)
        
        # Clean and deduplicate
        seen = set()
        cleaned = []
        for s in services:
            s = re.sub(r'^\d+\.\s*', '', s)
            s = s.strip()
            if s and s not in seen and len(s) < 60:
                seen.add(s)
                cleaned.append(s)
        
        return cleaned
    
    def _get_tech(self, text: str) -> List[str]:
        tech = []
        for t in self.tech_keywords:
            if t.lower() in text:
                tech.append(t)
        return tech
    
    def _get_clients(self, text: str) -> List[str]:
        clients = []
        patterns = [
            r'(?:clients|customers|partners)\s+include\s+([^.\n]+)',
            r'trusted by\s+([^.\n]+)'
        ]
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                names = [n.strip() for n in match.split(',') if len(n.strip()) > 3]
                clients.extend(names[:5])
        return clients
    
    def _get_industries(self, text: str) -> List[str]:
        industries = []
        industry_list = [
            'AI', 'Machine Learning', 'Data Science', 'SaaS', 'Cloud Computing',
            'Cybersecurity', 'Fintech', 'Healthtech', 'Edtech', 'E-commerce',
            'Analytics', 'Automation', 'IoT', 'Blockchain'
        ]
        for industry in industry_list:
            if industry.lower() in text:
                industries.append(industry)
        return industries
    

# Create instance
company_discovery = CompanyDiscoveryV2()
