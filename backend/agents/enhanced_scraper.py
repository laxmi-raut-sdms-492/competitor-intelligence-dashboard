"""
Enhanced Scraper Agent - Improved filtering for services
"""

import re
import time
import asyncio
from datetime import datetime
from typing import Dict, Any, List, Optional
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from .base_agent import BaseAgent
from .site_crawler import SiteCrawler, JUNK_LINK_TEXT, report_progress
from .google_company_info import lookup_company_info, find_founders
from . import ai_reader
from concurrent.futures import ThreadPoolExecutor

# Terms whose spelling needs a special pattern to avoid false matches
# (e.g. "Go" in "Google", "Express" in "express delivery").
SPECIAL_TERM_PATTERNS = {
    'Go': r'\bGolang\b|\bGo(?=\s+(?:language|lang|developers?|programming|microservices)\b)',
    'Express': r'\bExpress\.?js\b',
    'Spark': r'\b(?:Apache\s+Spark|PySpark)\b|\bSpark(?=\s+(?:SQL|Streaming|jobs?|clusters?)\b)',
    '.NET': r'(?<![A-Za-z0-9])(?:ASP)?\.NET\b',
    'C#': r'(?<![A-Za-z0-9])C#(?![A-Za-z0-9#])',
    'Node.js': r'\bNode(?:\.js|JS|\s+JS)\b',
    'Vue.js': r'\bVue(?:\.js|JS)?\b',
    'Next.js': r'\bNext(?:\.js|JS)\b',
    'PowerBI': r'\bPower\s?BI\b',
    'PostgreSQL': r'\bPostgre(?:SQL|s)\b|\bPostgres\b',
    'Kubernetes': r'\bKubernetes\b|\bK8s\b',
    'Scikit-learn': r'\b[Ss]cikit-learn\b',
}
# Ordinary English words or short names: only match with exact capitals
CASE_SENSITIVE_TERMS = {'React', 'Rust', 'Pandas', 'Flask', 'Swift', 'Oracle', 'Gemini',
                        'Python', 'Java', 'Angular', 'Spring Boot', 'Snowflake', 'Express'}
_TERM_CACHE: Dict[tuple, Any] = {}


def find_terms(text: str, terms: List[str]) -> List[str]:
    """Return the terms that appear in text as whole words (not inside other words).
    Short names (4 letters or fewer, e.g. AI, AWS, Git) must match capitals exactly."""
    found = []
    for term in terms:
        key = (term,)
        if key not in _TERM_CACHE:
            if term in SPECIAL_TERM_PATTERNS:
                pattern = re.compile(SPECIAL_TERM_PATTERNS[term])
            else:
                flags = 0 if (len(term) <= 4 or term in CASE_SENSITIVE_TERMS) else re.IGNORECASE
                pattern = re.compile(r'(?<![A-Za-z0-9])' + re.escape(term) + r'(?![A-Za-z0-9])', flags)
            _TERM_CACHE[key] = pattern
        if _TERM_CACHE[key].search(text):
            found.append(term)
    return found

class EnhancedScraperAgent(BaseAgent):
    def __init__(self):
        super().__init__("EnhancedScraperAgent")
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        })
        
        # Keywords to filter out (navigation, footer, generic)
        self.skip_keywords = [
            'let\'s connect', 'contact us', 'sign in', 'register', 'login',
            'privacy policy', 'terms of use', 'cookie policy', 'about us',
            'careers', 'blog', 'news', 'events', 'webinars', 'podcasts',
            'sitemap', 'help', 'support', 'faq', 'search', 'menu',
            'home', 'back to top', 'view all', 'read more', 'learn more',
            'get started', 'request demo', 'free trial', 'download',
            'follow us', 'share', 'subscribe', 'newsletter'
        ]
        
        # Country/region names to filter out
        self.country_names = [
            'afghanistan', 'albania', 'algeria', 'andorra', 'angola', 'antigua', 'argentina',
            'armenia', 'australia', 'austria', 'azerbaijan', 'bahamas', 'bahrain', 'bangladesh',
            'barbados', 'belarus', 'belgium', 'belize', 'benin', 'bhutan', 'bolivia',
            'bosnia', 'botswana', 'brazil', 'brunei', 'bulgaria', 'burkina', 'burundi',
            'cambodia', 'cameroon', 'canada', 'cape verde', 'central african', 'chad',
            'chile', 'china', 'colombia', 'comoros', 'congo', 'costa rica', 'croatia',
            'cuba', 'cyprus', 'czech', 'denmark', 'djibouti', 'dominica', 'dominican',
            'ecuador', 'egypt', 'el salvador', 'equatorial guinea', 'eritrea', 'estonia',
            'ethiopia', 'fiji', 'finland', 'france', 'gabon', 'gambia', 'georgia',
            'germany', 'ghana', 'greece', 'grenada', 'guatemala', 'guinea', 'guyana',
            'haiti', 'honduras', 'hungary', 'iceland', 'india', 'indonesia', 'iran',
            'iraq', 'ireland', 'israel', 'italy', 'ivory coast', 'jamaica', 'japan',
            'jordan', 'kazakhstan', 'kenya', 'kiribati', 'kuwait', 'kyrgyzstan', 'laos',
            'latvia', 'lebanon', 'lesotho', 'liberia', 'libya', 'liechtenstein', 'lithuania',
            'luxembourg', 'madagascar', 'malawi', 'malaysia', 'maldives', 'mali', 'malta',
            'marshall islands', 'mauritania', 'mauritius', 'mexico', 'micronesia', 'moldova',
            'monaco', 'mongolia', 'montenegro', 'morocco', 'mozambique', 'myanmar', 'namibia',
            'nauru', 'nepal', 'netherlands', 'new zealand', 'nicaragua', 'niger', 'nigeria',
            'north korea', 'north macedonia', 'norway', 'oman', 'pakistan', 'palau', 'panama',
            'papua new guinea', 'paraguay', 'peru', 'philippines', 'poland', 'portugal',
            'qatar', 'romania', 'russia', 'rwanda', 'saint kitts', 'saint lucia',
            'saint vincent', 'samoa', 'san marino', 'sao tome', 'saudi arabia', 'senegal',
            'serbia', 'seychelles', 'sierra leone', 'singapore', 'slovakia', 'slovenia',
            'solomon islands', 'somalia', 'south africa', 'south korea', 'south sudan',
            'spain', 'sri lanka', 'sudan', 'suriname', 'swaziland', 'sweden', 'switzerland',
            'syria', 'taiwan', 'tajikistan', 'tanzania', 'thailand', 'timor-leste', 'togo',
            'tonga', 'trinidad', 'tunisia', 'turkey', 'turkmenistan', 'tuvalu', 'uganda',
            'ukraine', 'united arab emirates', 'united kingdom', 'united republic of',
            'united states', 'uruguay', 'uzbekistan', 'vanuatu', 'vatican', 'venezuela',
            'vietnam', 'yemen', 'zambia', 'zimbabwe'
        ]
        
        # Common generic words to filter out
        self.generic_words = [
            'services', 'solutions', 'offerings', 'expertise', 'capabilities',
            'about', 'contact', 'home', 'menu', 'back', 'support', 'help',
            'faq', 'events', 'news', 'blog', 'careers', 'partners', 'clients'
        ]
    
    async def process(self, input_data: Dict) -> Dict:
        urls = input_data.get("urls", [])
        self.log(f"Starting enhanced scrape of {len(urls)} companies")

        # All companies are read at the same time, in background threads,
        # so the server stays responsive while a long read is running.
        results = await asyncio.gather(*[asyncio.to_thread(self._scrape_one_safe, url) for url in urls])
        return {"scraped_data": list(results), "total": len(results)}

    def _scrape_one_safe(self, url: str) -> Dict:
        try:
            result = {"url": url, "data": self._scrape_company(url), "status": "success"}
            report_progress(url, stage="done")
            return result
        except Exception as e:
            self.log(f"Error: {str(e)}")
            report_progress(url, stage="failed")
            return {"url": url, "error": str(e), "status": "failed"}

    def _scrape_company(self, url: str) -> Dict:
        """Read the important pages of the website (see site_crawler.py) and extract company data."""
        crawler = SiteCrawler(url, log=self.log)
        pages = crawler.crawl()
        if not pages:
            raise Exception("Could not open the website")

        home = pages[0]

        def of_kind(*kinds):
            return [p for p in pages if p['kind'] in kinds]

        service_pages = of_kind('services', 'products')
        about_pages = of_kind('about')
        client_pages = of_kind('clients')
        team_pages = of_kind('team')

        # Text from the pages that describe the company itself
        main_text = " ".join(p['text'] for p in [home] + service_pages + about_pages + of_kind('industries'))
        all_text = " ".join(p['text'] for p in pages)

        # Services, in order of trust:
        # 1. What the site itself lists under its Services menu / section (any names, any business)
        # 2. The main heading of each service page
        # 3. Only if the site has no clear Services list: the older guesses (keyword list, page sections)
        menu_services = []
        for p in [home] + service_pages:
            menu_services.extend(self._clean_menu_label(label) for _, label in p.get('service_links', []))
        named_urls = {u.rstrip('/') for p in [home] + service_pages for u, _ in p.get('service_links', [])}
        unnamed_pages = [p for p in service_pages if p['url'].rstrip('/') not in named_urls]
        services = [s for s in menu_services if s] + self._service_page_headings(unnamed_pages)
        if len([s for s in menu_services if s]) < 3:
            guessed = self._extract_services_clean(main_text, home['soup'], *[p['soup'] for p in service_pages])
            services += [n for n in (self._clean_service_name(x) for x in guessed) if n]
        services = self._dedupe(services)

        # Technologies: anywhere on the pages read (whole words only)
        tech_stack = self._extract_tech_clean(all_text)

        # Clients: home page and case-study / client pages
        company_name = self._extract_company_name_clean(home['soup'], home['url'])

        # Clients: case-study headings, client logo names, and "trusted by X, Y" phrases
        clients = self._case_study_clients(client_pages)
        for p in [home] + client_pages:
            clients.extend(self._logo_clients(p['soup']))
            clients.extend(self._trusted_by_clients(p['text']))
        own = company_name.lower()
        clients = list(dict.fromkeys(
            c for c in clients
            if self._looks_like_name(c) and c.lower() not in own and own not in c.lower()
        ))

        about = self._company_description(home, about_pages, main_text, company_name)
        # Founded year: only the homepage and about pages talk about the company's history
        history_text = " ".join(p['text'] for p in [home] + about_pages)
        founded_year = self._extract_founded_year_clean(history_text)

        # Company size (Startup / Small / Medium / Enterprise / Unknown)
        size_text = " ".join([main_text] + [p['text'] for p in of_kind('careers', 'team')])
        # Google (founded, size, founder, HQ, type) and Wikidata are looked up at the same time
        city = self._company_city(pages)
        report_progress(url, stage="ai")   # loading screens: pages read, now the AI and Google lookups
        # AI reading of the pages runs alongside (Gemini, else Gemma, else none: see ai_reader.py)
        with ThreadPoolExecutor(max_workers=3) as pool:
            google_job = pool.submit(lookup_company_info, company_name, home['url'], city)
            wikidata_job = pool.submit(self._lookup_wikidata, company_name, url, home.get('title') or '')
            ai_job = pool.submit(ai_reader.read_company, pages, company_name, home['url'])
            google, wikidata = google_job.result(), wikidata_job.result()
            ai, read_by = ai_job.result()
        ai = ai or {}

        # The AI's reading (checked against the page text) replaces the rule-based lists;
        # the rules are kept as a backup when the AI isn't available or finds nothing
        # Services: the site's own Services menu stays (complete and exact); the AI adds what it found
        menu_list = [s for s in menu_services if s]
        services = self._dedupe((menu_list if len(menu_list) >= 3 else []) + (ai.get("services") or services))
        products = ai.get("products", [])
        tech_stack = ai.get("technologies") or tech_stack
        clients = ai.get("clients") or clients
        if ai.get("description") and not home.get('description'):
            about = ai["description"]          # the site's own Google description still comes first
        if founded_year == "Unknown" and ai.get("founded_year"):
            founded_year = ai["founded_year"]   # stated on the website, found by the AI

        # Founded year: the website's own clear statement, then Google, then Wikidata, then weak hints
        if founded_year == "Unknown" and google.get("founded_year"):
            founded_year = google["founded_year"]
        if founded_year == "Unknown" and wikidata.get("founded_year"):
            founded_year = wikidata["founded_year"]
        if founded_year == "Unknown":
            founded_year = self._find_year(history_text, self.FOUNDED_WEAK) or "Unknown"
        team_count = self._count_team_members(team_pages[0] if team_pages else {})
        company_size = self._extract_company_size(size_text, founded_year, wikidata, team_count, google)

        # Founder / CEO: named on the company's own About/Team pages first, then Google.
        # Testimonials are removed first: they are signed by clients ("Jane Doe, Founder of X").
        people_text = [self._text_without_quotes(p['soup']) for p in about_pages + team_pages]
        # The AI's founders count only when the site says so next to the name ("Founder", "CEO"...):
        # a name in a client review ("Yogesh and his team...") is not proof
        ai_founders = self._named_with_role(ai.get("founders") or [],
                                            people_text + [self._text_without_quotes(home['soup'])])
        founders = find_founders(people_text, company_name) or ai_founders or google.get("founders", [])
        founders = self._full_names(founders, google.get("founders", []))
        headquarters = google.get("headquarters") or city
        business_type = google.get("business_type") or ai.get("business_type", "")

        industry = ai.get("industries") or self._extract_industry_clean(main_text)

        return {
            "company_name": company_name,
            "url": url,
            "services": services[:30],
            "products": products,
            "tech_stack": tech_stack[:15],
            "clients": {"names": clients[:15]},
            "about": about[:500],
            "founded_year": founded_year,
            "company_size": company_size,
            "founders": founders,
            "headquarters": headquarters,
            "business_type": business_type,
            "industry": industry[:10],
            "page_title": home.get('title', ''),
            "meta_description": home.get('description', ''),
            "pages_read": [{"url": p['url'], "kind": p['kind']} for p in pages],
            "pages_blocked": list(crawler.blocked_urls),         # refused by the site: details may be missing
            "articles_skipped": list(crawler.skipped_articles),  # blog posts found in menus, not read
            "read_by": read_by,    # "gemini", "gemma" or "basic" (no AI)
            "contact": self._extract_contact(pages, home['url']),
        }

    # Social networks recognised in links: name -> pattern of a company/profile link
    SOCIAL_SITES = {
        'linkedin': re.compile(r'linkedin\.com/(?:company|school|showcase|in)/[^/?#\s]+', re.I),
        'facebook': re.compile(r'facebook\.com/(?!sharer|share|dialog|plugins|tr\b)[^/?#\s]+', re.I),
        'instagram': re.compile(r'instagram\.com/(?!p/|reel/|explore/)[^/?#\s]+', re.I),
        'twitter': re.compile(r'(?:twitter|x)\.com/(?!intent|share|home|hashtag)[^/?#\s]+', re.I),
        'youtube': re.compile(r'youtube\.com/(?:@|c/|channel/|user/)[^/?#\s]+', re.I),
        'github': re.compile(r'github\.com/[^/?#\s]+', re.I),
    }
    EMAIL_RE = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
    PHONE_RE = re.compile(r'(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?){2,4}\d{3,5}')

    def _extract_contact(self, pages: List[Dict], site_url: str) -> Dict[str, Any]:
        """Emails, phone numbers and social media links found on the pages read
        (mailto:/tel: links and social links anywhere; plain-text emails/phones on contact pages)."""
        emails, phones, social = [], [], {}
        contact_pages = [p for p in pages if p.get('kind') in ('contact', 'home', 'about')]

        for p in pages:
            soup = p.get('soup')
            if not soup:
                continue
            for a in soup.find_all('a', href=True):
                href = a['href'].strip()
                low = href.lower()
                if low.startswith('mailto:'):
                    emails.append(href[7:].split('?')[0].strip())
                elif low.startswith('tel:'):
                    phones.append(href[4:].strip())
                else:
                    for name, pattern in self.SOCIAL_SITES.items():
                        m = pattern.search(href)
                        if m and name not in social:
                            social[name] = 'https://' + re.sub(r'^(?:https?://)?(?:www\.)?', '', m.group(0))

        for p in contact_pages:
            text = p.get('text', '')
            emails.extend(self.EMAIL_RE.findall(text))
            if p.get('kind') == 'contact':
                phones.extend(m.strip() for m in self.PHONE_RE.findall(text)
                              if 10 <= len(re.sub(r'\D', '', m)) <= 13)

        junk_email = re.compile(r'\.(?:png|jpe?g|gif|svg|webp)$|example\.|sentry|wixpress|@\dx\.', re.I)
        emails = [e.lower().rstrip('.') for e in emails if '@' in e and not junk_email.search(e)]
        seen_digits, clean_phones = set(), []
        for ph in phones:
            digits = re.sub(r'\D', '', ph)
            if 8 <= len(digits) <= 15 and digits[-10:] not in seen_digits:
                seen_digits.add(digits[-10:])
                clean_phones.append(re.sub(r'\s+', ' ', ph))

        contact_page = next((p['url'] for p in pages if p.get('kind') == 'contact'), '')
        return {
            "emails": list(dict.fromkeys(emails))[:5],
            "phones": clean_phones[:5],
            "social": social,
            "contact_page": contact_page,
            "website": site_url,
        }

    @staticmethod
    def _clean_menu_label(label: str) -> Optional[str]:
        """Menu labels are already service names; only tidy them ("Tally AMC Services  →")."""
        label = re.sub(r'\s+', ' ', label).strip(' →›»>-–|↗')
        # Button words stuck to the name: "Legacy modernization Learn more", "What we do Back"
        label = re.sub(r'\s+(?:learn more|read more|know more|explore|back|view|details)$', '', label, flags=re.I).strip()
        if len(label) < 3 or len(label.split()) > 8 or re.search(r'[.!?]\s', label):
            return None
        # Menu group titles, not services: "All Solutions", "By Industry", "What we do"
        if re.match(r'^(?:all|by)\s', label, re.I) or label.lower() in JUNK_LINK_TEXT:
            return None
        return label

    @staticmethod
    def _dedupe(names: List[str]) -> List[str]:
        """Remove repeats, ignoring capitals and a trailing 'Services' ('AI Development' = 'AI Development Services')."""
        seen, result = set(), []
        for name in names:
            key = name.lower().strip()
            key = re.sub(r'\s+in\s+[a-z ]+$', '', key)                          # "... in Pune"
            key = re.sub(r'\s+(?:services?|solutions?|development)$', '', key)
            key = re.sub(r'[^a-z0-9]+', ' ', key).strip()
            if key and key not in seen:
                seen.add(key)
                result.append(name)
        return result

    @staticmethod
    def _clean_service_name(name: str) -> Optional[str]:
        """'Agentic AI development: agents that work for you' -> 'Agentic AI development'.
        Slogans and sentences ('Different priorities. One outcome.') are dropped."""
        name = re.split(r'\s*[:|–—]\s+|\s+-\s+|,\s+', name.strip())[0].strip(' .')
        if not name or re.search(r'[.!?]\s', name) or len(name.split()) > 7 or len(name) < 3:
            return None
        return name

    @staticmethod
    def _looks_like_name(text: str) -> bool:
        """A client name is 1-5 words, each starting with a capital or digit ('Tata Motors',
        'Bank of America'), not a sentence scrap like 'and they' or 'on four continents'."""
        words = text.strip().split()
        if not 1 <= len(words) <= 5:
            return False
        small = {'of', 'and', '&', 'the', 'for', 'de', 'la'}
        labels = {'brands', 'clients', 'customers', 'partners', 'logos', 'testimonials', 'industries',
                  'services', 'solutions', 'products', 'home', 'menu', 'contact', 'about', 'careers'}
        not_companies = {'chatbot', 'bot', 'app', 'application', 'website', 'portal', 'dashboard',
                         'platform', 'system', 'tool', 'solution', 'project', 'mvp', 'prototype',
                         'agent', 'assistant', 'module', 'engine', 'pipeline', 'model', 'case', 'study'}
        if words[0].lower() in small or text.strip().lower() in labels \
                or words[-1].lower().rstrip('s') in not_companies:
            return False
        return all(w[0].isupper() or w[0].isdigit() or w.lower() in small for w in words)

    CLIENT_SECTION = re.compile(r'client|customer|partner|brand|logo|trusted', re.I)

    def _logo_clients(self, soup) -> List[str]:
        """Names of client logos: the image description (alt text) inside a clients/logos section."""
        names = []
        for section in soup.find_all(['div', 'section', 'ul'], class_=self.CLIENT_SECTION):
            for img in section.find_all('img'):
                label = (img.get('alt') or img.get('title') or '').strip()
                label = re.sub(r'(?i)\b(logo|image|img|icon|client|brand)s?\b|[_\-]+', ' ', label)
                label = re.sub(r'\s+', ' ', label).strip()
                if label:
                    names.append(label)
        return names

    @staticmethod
    def _trusted_by_clients(text: str) -> List[str]:
        """'Trusted by Tata Motors, Infosys and HDFC Bank' -> the three names."""
        names = []
        pattern = r'(?:trusted by|clients include|customers include|clients like|worked with)\s+([^.;:!?]{5,150})'
        for match in re.findall(pattern, text, re.IGNORECASE):
            for name in re.split(r',\s*|\s+and\s+|\s*&\s*', match):
                names.append(name.strip())
        return names

    FOUNDER_ROLE = re.compile(r'\b(?:co-?founders?|founders?|founded by|started by|ceo|chief executive|'
                              r'managing director|owner|proprietor)\b', re.I)

    def _named_with_role(self, names: List[str], texts: List[str], window: int = 60) -> List[str]:
        """Names that appear in the texts with a founder / CEO word close by (within `window` characters)."""
        kept = []
        for name in names:
            for t in texts:
                for m in re.finditer(re.escape(name), t, re.I):
                    near = t[max(0, m.start() - window):m.end() + window]
                    if self.FOUNDER_ROLE.search(near):
                        kept.append(name)
                        break
                if name in kept:
                    break
        return kept

    @staticmethod
    def _full_names(names: List[str], other_names: List[str]) -> List[str]:
        """Founder names always in full (first + last name). A short one ("Yogesh", "Yogesh P.") becomes
        the full name from Google when it starts the same way ("Yogesh Patil"); if there is none, it is
        dropped and Google's full names are used instead."""
        def is_full(n):
            return len([w for w in n.split() if len(w.strip('.')) > 1]) >= 2
        result = []
        for name in names:
            if is_full(name):
                full = name
            else:
                first = name.split()[0].lower() if name.split() else ''
                full = next((o for o in other_names if is_full(o) and o.lower().split()[0] == first), None)
            if full and full not in result:
                result.append(full)
        return result or [o for o in other_names if is_full(o)]

    @staticmethod
    def _text_without_quotes(soup) -> str:
        """Page text without testimonials, reviews, quotes, client logos, scripts and menus."""
        copy = BeautifulSoup(str(soup), 'html.parser')
        for tag in copy(['script', 'style', 'noscript', 'nav', 'header', 'footer', 'blockquote']):
            tag.decompose()
        for tag in copy.find_all(class_=re.compile(r'testimonial|review|quote|feedback|client|slider|carousel', re.I)):
            tag.decompose()
        return re.sub(r'\s+', ' ', copy.get_text(' ')).strip()

    INDIAN_STATES = ('Maharashtra|Karnataka|Telangana|Tamil Nadu|Gujarat|Delhi|Haryana|Uttar Pradesh|'
                     'West Bengal|Kerala|Rajasthan|Madhya Pradesh|Punjab|Andhra Pradesh|Odisha|Goa|Bihar')

    def _company_city(self, pages: List[Dict]) -> str:
        """The city in the company's own address: business info for search engines (JSON-LD),
        else an address like "Sinhgad Road, Pune, Maharashtra 411051"."""
        ordered = sorted(pages, key=lambda p: {'contact': 0, 'home': 1, 'about': 2}.get(p['kind'], 3))
        for p in ordered:
            for script in p['soup'].find_all('script', type='application/ld+json'):
                m = re.search(r'"addressLocality"\s*:\s*"([^"]{2,40})"', script.string or '')
                if m:
                    return m.group(1).split(',')[0].strip()
        patterns = [
            r'\b([A-Z][a-z]{2,20})\s*,?\s*(?:' + self.INDIAN_STATES + r')\s*[-,]?\s*\d{3}\s?\d{3}\b',  # Pune, Maharashtra 411051
            r'\b([A-Z][a-z]{2,20})\s*[-–]\s*\d{3}\s?\d{3}\b',                                          # Pune - 411051
            r'\b([A-Z][a-z]{2,20}),\s*[A-Z]{2}\s+\d{5}\b',                                               # Austin, TX 78701
            r'\b([A-Z][a-z]{2,20})\s*,\s*(?:' + self.INDIAN_STATES + r')\b',                                 # Pune, Maharashtra
            r'\b([A-Z][a-z]{2,20})\s*,\s*India\b',                                                         # Pune, India
            r'\b([A-Z][a-z]{2,20})\s+\d{3}\s?\d{3}\b',                                                    # Pune 411045
        ]
        for p in ordered:
            # The first address on the page is usually the main office ("Pune ..., then Nashik ...")
            found = [m for pattern in patterns for m in [re.search(pattern, p['text'])] if m]
            if found:
                return min(found, key=lambda m: m.start()).group(1)
        return ''

    def _case_study_clients(self, client_pages: List[Dict]) -> List[str]:
        """A page like /case-studies/saxo-bank is about one client: its heading usually names it."""
        names = []
        for p in client_pages:
            if len([x for x in urlparse(p['url']).path.split('/') if x]) < 2:
                continue
            h1 = p['soup'].find('h1')
            heading = re.sub(r'\s+', ' ', h1.get_text(' ', strip=True)) if h1 else ''
            name = self._clean_service_name(heading) or ''
            if self._looks_like_name(name) and len(name.split()) <= 4:
                names.append(name)
                continue
            # Heading is a headline: use the address instead (/clients/bmw), spelled as on the page ("BMW")
            slug = [x for x in urlparse(p['url']).path.split('/') if x][-1]
            words = [w for w in re.split(r'[-_]+', slug) if w]
            if 1 <= len(words) <= 3:
                match = re.search(r'(?<![A-Za-z0-9])' + r'[\s-]+'.join(map(re.escape, words)) + r'(?![A-Za-z0-9])',
                                  p['text'], re.IGNORECASE)
                if match and self._looks_like_name(match.group(0)):
                    names.append(match.group(0))
        return names

    def _service_page_headings(self, service_pages: List[Dict]) -> List[str]:
        """A page like /services/ai-development is about one service: its main heading is the service name."""
        names = []
        for p in service_pages:
            if len([x for x in urlparse(p['url']).path.split('/') if x]) < 2:
                continue
            h1 = p['soup'].find('h1')
            name = re.sub(r'\s+', ' ', h1.get_text(' ', strip=True)) if h1 else ''
            name = self._clean_service_name(name) or ''
            if 3 <= len(name) <= 60 and name.lower() not in self.generic_words \
                    and name.lower() not in JUNK_LINK_TEXT \
                    and (len(name.split()) >= 2 or self._is_valid_service(name)):
                names.append(name)
        return names

    def _is_valid_service(self, text: str) -> bool:
        """Check if text is a valid service name"""
        if not text or len(text) < 3 or len(text) > 80:
            return False
        
        text_lower = text.lower()
        
        # Skip if it's a country name (whole words, so "performance" is not "oman")
        if find_terms(text_lower, self.country_names):
            return False
        
        # Skip if it is only a generic word ("Services"), but keep "Cloud Services"
        if text_lower in self.generic_words:
            return False
        
        # Skip if it's navigation/footer text
        for skip in self.skip_keywords:
            if skip in text_lower:
                return False
        
        # Must contain service-related words
        service_indicators = [
            'development', 'services', 'solutions', 'consulting', 'engineering',
            'design', 'build', 'cloud', 'data', 'ai', 'analytics', 'security',
            'automation', 'integration', 'management', 'transformation',
            'strategy', 'architecture', 'platform', 'infrastructure'
        ]
        
        has_indicator = bool(find_terms(text_lower, [i for i in service_indicators if i != 'ai'])) \
            or bool(find_terms(text, ['AI']))
        if not has_indicator:
            # Check if it's a common service name
            common_services = [
                'artificial intelligence', 'machine learning', 'cloud computing',
                'cybersecurity', 'digital transformation', 'data analytics',
                'software development', 'web development', 'mobile development',
                'devops', 'iot', 'blockchain', 'saas', 'enterprise solutions'
            ]
            if not any(service in text_lower for service in common_services):
                return False
        
        return True
    
    def _extract_services_clean(self, text: str, *soups) -> List[str]:
        """Extract services with clean filtering"""
        services = []
        
        # Common service keywords to look for
        service_keywords = [
            'AI Development', 'Machine Learning', 'Deep Learning', 'NLP', 'Computer Vision',
            'Custom Software Development', 'Web Development', 'Mobile Development',
            'Cloud Computing', 'Cloud Services', 'DevOps', 'Data Analytics',
            'Data Engineering', 'Digital Transformation', 'IoT', 'Blockchain',
            'Cybersecurity', 'Enterprise Solutions', 'SaaS', 'API Development',
            'IT Consulting', 'Managed Services', 'Quality Assurance', 'Automation',
            'RPA', 'Business Intelligence', 'Big Data', 'Application Modernization',
            'Cloud Migration', 'Infrastructure Management', 'Security Consulting',
            'Strategy Consulting', 'Product Engineering', 'Platform Engineering',
            'Salesforce', 'SAP', 'Oracle', 'ERP', 'CRM', 'Data Science',
            'AI Consulting', 'MLOps', 'DevSecOps', 'Cloud Native Development',
            'Microservices', 'Serverless', 'Containerization', 'Kubernetes',
            'Azure', 'AWS', 'GCP', 'Snowflake', 'Databricks', 'Tableau', 'PowerBI',
            'React', 'Angular', 'Vue.js', 'Node.js', 'Python', 'Java', 'Go', 'Rust'
        ]
        
        # Check for each keyword
        for keyword in find_terms(text, service_keywords):
            if self._is_valid_service(keyword):
                services.append(keyword)
        
        # Also extract from HTML sections
        for soup in soups:
            if not soup:
                continue
            
            # Look for service sections
            service_sections = soup.find_all(['div', 'section', 'ul'], 
                class_=re.compile(r'service|solution|offer|capability|expertise|what we do', re.I))
            
            for section in service_sections:
                # Get headings and list items
                items = section.find_all(['h2', 'h3', 'h4', 'h5', 'li', 'strong', 'b', 'span'])
                for item in items:
                    item_text = item.get_text(strip=True)
                    if self._is_valid_service(item_text):
                        services.append(item_text)
        
        # Also look for service-related paragraphs
        for soup in soups:
            if not soup:
                continue
            paragraphs = soup.find_all('p')
            for p in paragraphs:
                p_text = p.get_text(strip=True)
                if len(p_text) > 10 and len(p_text) < 100:
                    if any(word in p_text.lower() for word in ['offer', 'provide', 'service', 'solution', 'develop', 'build']):
                        if self._is_valid_service(p_text):
                            services.append(p_text)
        
        # Remove duplicates and clean
        seen = set()
        unique = []
        for s in services:
            s = s.strip()
            # Remove numbering
            s = re.sub(r'^\d+\.\s*', '', s)
            s = re.sub(r'^[•●·\-*]\s*', '', s)
            if s and len(s) > 3 and s not in seen:
                seen.add(s)
                unique.append(s)
        
        return unique
    
    def _extract_tech_clean(self, text: str) -> List[str]:
        """Extract technology stack"""
        tech_stack = []
        
        technologies = [
            'Python', 'JavaScript', 'TypeScript', 'React', 'Angular', 'Vue.js', 'Next.js',
            'Node.js', 'Express', 'Django', 'Flask', 'Spring Boot', 'Java', 'C#', '.NET',
            'Go', 'Rust', 'AWS', 'Azure', 'GCP', 'Docker', 'Kubernetes',
            'TensorFlow', 'PyTorch', 'Scikit-learn', 'Pandas', 'NumPy',
            'MongoDB', 'PostgreSQL', 'MySQL', 'Redis', 'Elasticsearch',
            'Kafka', 'Spark', 'Hadoop', 'Tableau', 'PowerBI', 'Snowflake', 'Databricks',
            'Git', 'GitHub', 'GitLab', 'Jenkins', 'Terraform', 'Salesforce', 'SAP', 'Oracle',
            'OpenAI', 'LangChain', 'LLM', 'RAG', 'Gemini', 'ChatGPT'
        ]
        
        tech_stack = find_terms(text, technologies)
        return tech_stack
    
    def _extract_clients_clean(self, text: str, soup) -> List[str]:
        """Extract client names"""
        clients = []
        
        # Look for client sections
        if soup:
            client_sections = soup.find_all(['div', 'section', 'ul'], 
                class_=re.compile(r'client|customer|partner|brand|clientele', re.I))
            for section in client_sections:
                section_text = section.get_text()
                # Look for company names
                company_pattern = r'\b([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,3})\b'
                matches = re.findall(company_pattern, section_text)
                for match in matches:
                    clean = match.strip()
                    if 3 < len(clean) < 40:
                        skip_words = ['Client', 'Customer', 'Partner', 'Brand', 'Logo', 'Trusted', 'View', 'All']
                        if clean not in skip_words and not any(word in clean.lower() for word in ['logo', 'icon', 'button']):
                            clients.append(clean)
        
        # Also look in text
        patterns = [
            r'(?:clients|customers|partners|trusted by)[:\s]+([^.\n]{10,80})',
            r'worked with\s+([^.\n]{10,80})'
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                names = re.split(r',\s*|\s+and\s+|\s*&\s*', match)
                for name in names:
                    clean = name.strip()
                    if 3 < len(clean) < 40:
                        skip_words = ['clients', 'customers', 'partners', 'include', 'trusted', 'more']
                        if not any(word in clean.lower() for word in skip_words):
                            clients.append(clean)
        
        return list(set(clients))
    
    def _extract_company_name_clean(self, soup, url: str) -> str:
        """Company name. Sources: the site-name tag, the business info for search engines
        (JSON-LD), and the page title. Titles are often "Service in City | Name", so the part
        that matches the website address wins (awrange.com -> "Awrange")."""
        host = urlparse(url).netloc.lower().removeprefix('www.')
        domain_label = host.split('.')[0]
        squash = lambda t: re.sub(r'[^a-z0-9]', '', t.lower())

        sources = []
        if soup:
            og = soup.find('meta', property='og:site_name')
            if og and og.get('content'):
                sources.append(og['content'])
            for script in soup.find_all('script', type='application/ld+json'):
                for match in re.finditer(r'"@type"\s*:\s*"(?:Organization|Corporation|LocalBusiness|ProfessionalService)"'
                                         r'[^{}]*?"name"\s*:\s*"([^"]{2,120})"', script.string or ''):
                    sources.append(match.group(1))
            if soup.title and soup.title.get_text(strip=True):
                sources.append(soup.title.get_text(strip=True))

        parts = []
        for source in sources:
            for part in re.split(r'\s*[|–—:•·]\s*|\s+-\s+', source):
                part = part.strip()
                if 2 < len(part) < 60:
                    parts.append(part)

        # 1st: a part that matches the website address
        if len(domain_label) >= 3:
            for part in parts:
                if domain_label in squash(part) or (len(squash(part)) >= 3 and squash(part) in domain_label):
                    return part
        # 2nd: the site-name tag, if it is short and simple
        if sources and soup and soup.find('meta', property='og:site_name') and parts:
            return parts[0]
        # 3rd: the website address itself ("deepai.org" -> "Deepai")
        if domain_label:
            return domain_label.capitalize()
        return "Unknown"

    def _company_description(self, home: Dict, about_pages: List[Dict], main_text: str,
                             company_name: str = '') -> str:
        """Short company description, in order of preference:
        1. The description the site gives Google (shown under its name in search results)
        2. The first real paragraphs of the About page (menus, header and footer skipped)
        3. The first real paragraphs of the homepage
        4. The old section-based guess"""
        soup = home['soup']
        for tag in (soup.find('meta', attrs={'name': 'description'}),
                    soup.find('meta', property='og:description'),
                    soup.find('meta', attrs={'name': 'twitter:description'})):
            text = re.sub(r'\s+', ' ', (tag.get('content') or '') if tag else '').strip()
            if len(text) >= 50:
                return text
        for page in about_pages[:1] + [home]:
            text = self._first_paragraphs(page['soup'], company_name)
            if text:
                return text
        return self._extract_about_clean(soup, about_pages[0]['soup'] if about_pages else None, main_text)

    # A paragraph about a person (founder bio), not about the company
    PERSON_BIO = re.compile(
        r'\b(?:is|was)\s+an?\s+(?:visionary|seasoned|passionate|experienced|dynamic|serial)\b'
        r'|\b(?:founder|co-founder|ceo|cto|coo|managing director|chairman|director|our leader)\b'
        r'|\b(?:he|she|his|her|him)\b', re.I)
    # A paragraph about the company itself
    COMPANY_WORDS = re.compile(r'\b(?:we|our|us|company|agency|firm|organi[sz]ation|team|business)\b', re.I)

    @classmethod
    def _first_paragraphs(cls, soup, company_name: str = '', max_chars: int = 400) -> str:
        """Real sentences about the company on a page. Skipped: menus, header, footer, forms,
        pop-ups, founder bios and testimonials/quotes. A paragraph that introduces the
        company ("AIS Solutions is a ...", "We are a ...") is put first."""
        skip = ('nav', 'header', 'footer', 'form', 'aside', 'button', 'blockquote')
        area = r'(?:site-|main-|top-|primary-)?(?:nav|navbar|navigation|menu|footer|header|cookie|popup|modal)\b'
        quote_area = r'testimonial|review|quote|feedback'
        name = (company_name or '').strip().lower()
        intro = re.compile(r'^(?:we\s+are|we\'re|at\s+' + re.escape(name) + r')\b|^' + re.escape(name) + r'\s+(?:is|are|was)\b', re.I) \
            if name else re.compile(r'^(?:we\s+are|we\'re)\b', re.I)

        candidates = []
        for p in soup.find_all('p'):
            parents = p.find_parents(['div', 'section', 'ul'])     # not <body>: its classes describe the whole page
            classes = [c for parent in parents for c in (parent.get('class') or [])]
            if p.find_parent(skip) or any(re.match(area, c, re.I) for c in classes) \
                    or any(re.search(quote_area, c, re.I) for c in classes):
                continue
            text = re.sub(r'\s+', ' ', p.get_text(' ', strip=True))
            if len(text) < 60 or len(text.split()) < 10 or re.search(r'\+?\d[\d\s-]{8,}|@\w', text):
                continue                                      # too short, or a phone/email line
            if cls.PERSON_BIO.search(text):
                continue                                      # about a person
            if text[:1] in '"“‘\'' or re.search(r'\b(?:I|my|me)\b', text):
                continue                                      # a testimonial / personal quote
            if not (cls.COMPANY_WORDS.search(text) or (name and name in text.lower())):
                continue
            candidates.append(text)

        candidates = list(dict.fromkeys(candidates))
        intro_paragraphs = [t for t in candidates if intro.search(t)]
        ordered = intro_paragraphs + [t for t in candidates if t not in intro_paragraphs]
        texts = []
        for text in ordered:
            texts.append(text)
            if sum(map(len, texts)) >= max_chars:
                break
        result = " ".join(texts)
        if len(result) > max_chars + 100:
            cut = result[:max_chars + 100]
            end = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
            result = cut[:end + 1] if end > 60 else cut.rsplit(' ', 1)[0] + '…'   # end at a full sentence
        return result

    def _extract_about_clean(self, home_soup, about_soup, text: str) -> str:
        """Extract about text"""
        soup = about_soup or home_soup
        if soup:
            about_section = soup.find(['div', 'section'], class_=re.compile(r'about|overview|company|hero', re.I))
            if about_section:
                about_text = about_section.get_text(strip=True)
                if len(about_text) > 50:
                    return about_text
        
        patterns = [
            r'(?:about|overview)[:\s]+([^.\n]{50,}[.][^.\n]{0,200})',
            r'we are\s+([^.\n]{50,}[.][^.\n]{0,200})'
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                return matches[0][:500]
        
        return "No about information available"
    
    # Clear statements of the founding year
    FOUNDED_STRONG = [
        r'\b(?:founded|established|incorporated|estd\.?|est\.)\s*(?:in|on|:|-)?\s*(?:[A-Z][a-z]+\s+)?(\d{4})\b',
        r'\b(?:year\s+of\s+(?:establishment|incorporation)|founding\s+year)\s*[:\-]?\s*(\d{4})\b',
        r'\b(\d{4})\s*[:\-]?\s*(?:company|we\s+were)?\s*(?:was\s+)?(?:founded|established|incorporated)\b',
        # "Our story: It all started in 2015", "our journey began in 2015"
        r'\bit\s+all\s+(?:started|began)\s+in\s+(\d{4})\b',
        r'\bour\s+(?:journey|story)\s+(?:started|began)\s+in\s+(\d{4})\b',
    ]
    # Weaker hints: only used when the website and Wikidata give nothing clearer.
    # A bare "since 2010" is NOT used ("part of our business since 2010" is not a founding year).
    FOUNDED_WEAK = [
        r'\b(?:in\s+business|operating|serving\s+(?:clients|customers)|been\s+around|trusted)\s+since\s+(\d{4})\b',
        r'\b(?:started|began)\s+(?:our\s+journey\s+)?in\s+(\d{4})\b',
    ]

    def _find_year(self, text: str, patterns: List[str]) -> Optional[str]:
        for pattern in patterns:
            for year in re.findall(pattern, text, re.IGNORECASE):
                if 1800 <= int(year) <= datetime.now().year:
                    return year
        return None

    def _extract_founded_year_clean(self, text: str) -> str:
        """Founding year from clear statements only ("founded in 1993", "Established: 2015")."""
        return self._find_year(text, self.FOUNDED_STRONG) or "Unknown"

    # A company founded within this many years counts as a Startup
    STARTUP_MAX_AGE_YEARS = 10

    @staticmethod
    def _size_from_employees(employees: int) -> str:
        if employees < 50:
            return "Startup"
        if employees < 200:
            return "Small Business"
        if employees < 1000:
            return "Medium Business"
        return "Enterprise"

    def _extract_company_size(self, text: str, founded_year: str,
                              wikidata: Optional[Dict] = None, team_count: int = 0,
                              google: Optional[Dict] = None) -> Dict[str, Any]:
        """Classify the company by size. Rules are tried in order; first match wins:
        1. Employee count stated on the website
        2. Employee count from Wikidata (well-known companies), else the employee range
           Google shows (LinkedIn, company-registry sites), e.g. "10–50 employees"
        3. Founded within the last STARTUP_MAX_AGE_YEARS years -> Startup
           (founded year from website/Wikidata, else estimated from
           "(c) 2015-2026" or "12+ years of experience")
        4. Self-description keywords ("we are a startup", "offices in 40 countries")
        5. People listed on the team page (only if founding year is unknown)
        6. Otherwise Unknown
        """
        wikidata = wikidata or {}

        # 1. Employee count on the website
        employees = self._extract_employee_count(text)
        if employees is not None:
            return {"category": self._size_from_employees(employees), "employees": employees, "source": "employee_count"}

        # 2a. Employee range from Google (LinkedIn, company-registry sites): "10–50 employees"
        google = google or {}
        if google.get("employees_min") and not wikidata.get("employees"):
            return {"category": self._size_from_employees(google["employees_min"]),
                    "employees": google["employees_min"], "employee_range": google.get("employee_range"),
                    "source": "google"}

        # 2. Employee count from Wikidata
        if wikidata.get("employees"):
            employees = wikidata["employees"]
            return {"category": self._size_from_employees(employees), "employees": employees, "source": "wikidata"}

        # 3. Founded year (stated, or estimated from other clues)
        year = founded_year if founded_year and founded_year.isdigit() else self._estimate_founded_year(text)
        if year:
            age = datetime.now().year - int(year)
            if 0 <= age <= self.STARTUP_MAX_AGE_YEARS:
                return {"category": "Startup", "employees": None, "source": "founded_year"}

        # 4. Keywords
        if re.search(r"\b(?:we\s+are|we're|is)\s+an?\s+(?:[\w-]+\s+){0,2}start-?up\b", text, re.IGNORECASE):
            return {"category": "Startup", "employees": None, "source": "keywords"}
        global_presence = re.search(
            r"(?:offices|presence|operations|locations)\s+in\s+(\d+)\+?\s+countries", text, re.IGNORECASE
        )
        if global_presence and int(global_presence.group(1)) >= 20:
            return {"category": "Enterprise", "employees": None, "source": "keywords"}

        # 5. Team page head-count (last resort: team pages often list only leaders)
        if not year and team_count >= 3:
            return {"category": self._size_from_employees(team_count), "employees": team_count, "source": "team_page"}

        # 6. Nothing found
        return {"category": "Unknown", "employees": None, "source": "none"}

    def _estimate_founded_year(self, text: str) -> Optional[str]:
        """Estimate founding year from indirect clues when it is not stated."""
        this_year = datetime.now().year
        # "(c) 2015-2026" / "Copyright 2015 - 2026"
        match = re.search(r"(?:©|&copy;|\(c\)|copyright)\s*(?:copyright\s*)?(\d{4})\s*[-–]\s*(\d{4})", text, re.IGNORECASE)
        if match and 1900 <= int(match.group(1)) < int(match.group(2)) <= this_year:
            return match.group(1)
        # "12+ years of experience"
        match = re.search(r"(\d{1,3})\+?\s*years?\s+of\s+(?:experience|excellence|expertise|innovation|service)", text, re.IGNORECASE)
        if match and 0 < int(match.group(1)) < 150:
            return str(this_year - int(match.group(1)))
        return None

    def _count_team_members(self, team_data: Dict) -> int:
        """Rough head-count from a team page: unique personal LinkedIn links or member cards."""
        soup = team_data.get('soup') if team_data else None
        if not soup:
            return 0
        title = (team_data.get('title') or '').lower()
        if 'leadership' in title or 'board' in title:
            return 0
        linkedin = {a['href'].split('?')[0].rstrip('/') for a in soup.find_all('a', href=True)
                    if 'linkedin.com/in/' in a['href']}
        cards = soup.find_all(class_=re.compile(r'team[-_]?member|member[-_]?card|person[-_]?card|staff[-_]?member', re.I))
        return max(len(linkedin), len(cards))

    def _lookup_wikidata(self, company_name: str, url: str, page_title: str = '') -> Dict[str, Any]:
        """Look up employee count and founding year on Wikidata (free, no API key).
        Only accepts an entry whose official website matches this company's domain."""
        result: Dict[str, Any] = {}
        domain = urlparse(url).netloc.lower().removeprefix('www.')
        if not domain:
            return result
        # Try the company name, then the page title ("Persistent Systems | ..."), then the domain ("deepai")
        title_name = re.split(r'\s[|\-–—:]\s', page_title.strip())[0].strip() if page_title else ''
        searches = [n for n in dict.fromkeys([company_name, title_name, domain.split('.')[0]])
                    if n and n != "Unknown" and len(n) <= 60]
        try:
            # 1st: find the company by its official website address (works even if the site blocks us)
            variants = '|'.join(f'P856={p}{w}{domain}{sl}' for p in ['https://', 'http://']
                                for w in ['www.', ''] for sl in ['/', ''])
            by_site = self._wikidata_get({"action": "query", "list": "search",
                                          "srsearch": f'haswbstatement:"{variants}"', "srlimit": 5})
            def candidate_lists():
                yield [x["title"] for x in by_site.get("query", {}).get("search", [])]
                # 2nd: search by name (only reached if the website lookup found no match)
                for name in searches:
                    found = self._wikidata_get({"action": "wbsearchentities", "search": name, "language": "en",
                                                "type": "item", "limit": 5})
                    yield [item["id"] for item in found.get("search", [])]

            for ids in candidate_lists():
                if not ids:
                    continue
                entities = self._wikidata_get({"action": "wbgetentities", "ids": "|".join(ids),
                                               "props": "claims|sitelinks"}).get("entities", {})
                for entity_id in ids:  # keep search ranking order
                    claims = entities.get(entity_id, {}).get("claims", {})
                    websites = [c["mainsnak"].get("datavalue", {}).get("value", "") for c in claims.get("P856", [])]
                    if not any(domain in urlparse(w).netloc.lower() for w in websites if isinstance(w, str)):
                        continue
                    employees = self._latest_claim(claims.get("P1128", []))
                    if employees:
                        result["employees"] = int(float(employees["amount"]))
                    else:
                        wiki_title = entities[entity_id].get("sitelinks", {}).get("enwiki", {}).get("title")
                        if wiki_title:
                            result.update(self._wikipedia_employees(wiki_title))
                    inception = self._latest_claim(claims.get("P571", []))
                    if inception:
                        result["founded_year"] = inception["time"][1:5]
                    return result
        except Exception as e:
            self.log(f"Wikidata lookup failed for {domain}: {e}")
        return result

    def _wikipedia_employees(self, title: str) -> Dict[str, Any]:
        """Read 'num_employees' from the English Wikipedia infobox."""
        try:
            resp = requests.get("https://en.wikipedia.org/w/api.php",
                                params={"action": "parse", "page": title, "prop": "wikitext",
                                        "section": 0, "format": "json"},
                                headers={'User-Agent': 'CompetitorIntel/1.0 (competitor intelligence dashboard)'},
                                timeout=8)
            wikitext = resp.json().get("parse", {}).get("wikitext", {}).get("*", "")
            line = re.search(r"\|\s*num_employees\s*=([^\n]*)", wikitext)
            if line:
                value = re.sub(r"\{\{[^{}|]*\|?|\}\}|<ref[^>]*/>|<ref.*?</ref>", " ", line.group(1))
                number = re.search(r"(\d{1,3}(?:,\d{3})+|\d+)", value)
                if number and int(number.group(1).replace(",", "")) > 0:
                    return {"employees": int(number.group(1).replace(",", ""))}
        except Exception as e:
            self.log(f"Wikipedia lookup failed for {title}: {e}")
        return {}

    def _wikidata_get(self, params: Dict) -> Dict:
        """GET the Wikidata API; on rate limit (HTTP 429) wait and retry once."""
        headers = {'User-Agent': 'CompetitorIntel/1.0 (competitor intelligence dashboard)'}
        params = {**params, "format": "json"}
        for attempt in range(2):
            resp = requests.get("https://www.wikidata.org/w/api.php", params=params, headers=headers, timeout=8)
            if resp.status_code == 429 and attempt == 0:
                wait = resp.headers.get("Retry-After", "")
                time.sleep(min(int(wait), 10) if wait.isdigit() else 3)
                continue
            resp.raise_for_status()
            return resp.json()
        return {}

    @staticmethod
    def _latest_claim(claims: List[Dict]) -> Optional[Dict]:
        """Pick the preferred value, else the one with the latest 'point in time' (P585)."""
        claims = [c for c in claims if c.get("rank") != "deprecated" and c["mainsnak"].get("datavalue")]
        if not claims:
            return None
        preferred = [c for c in claims if c.get("rank") == "preferred"]
        if preferred:
            return preferred[0]["mainsnak"]["datavalue"]["value"]
        def when(c):
            q = c.get("qualifiers", {}).get("P585", [])
            return q[0].get("datavalue", {}).get("value", {}).get("time", "") if q else ""
        return max(claims, key=when)["mainsnak"]["datavalue"]["value"]

    def _extract_employee_count(self, text: str) -> Optional[int]:
        """Find a stated employee count, e.g. 'team of 25', '500+ employees', '10,000 professionals'."""
        number = r"(\d{1,3}(?:,\d{3})+|\d+)"
        patterns = [
            number + r"\s*\+?\s*(?:employees|staff|team\s+members|professionals)\b",
            r"team\s+of\s+(?:over\s+|more\s+than\s+)?" + number,
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                count = int(match.group(1).replace(",", ""))
                if count > 0:
                    return count
        return None
    
    def _extract_industry_clean(self, text: str) -> List[str]:
        industries = []
        industry_list = [
            'AI', 'Machine Learning', 'Data Science', 'SaaS', 'Cloud Computing',
            'Cybersecurity', 'Fintech', 'Healthtech', 'Edtech', 'E-commerce',
            'Analytics', 'Automation', 'Robotics', 'IoT', 'Blockchain',
            'Healthcare', 'Finance', 'Retail', 'Manufacturing', 'Education',
            'Government', 'Telecom', 'Media', 'Energy', 'Banking', 'Insurance'
        ]
        industries = find_terms(text, industry_list)
        return industries
    
    def _get_meta_description(self, soup) -> str:
        meta = soup.find("meta", attrs={"name": "description"})
        return meta.get("content") if meta else None

    def _extract_clients_clean(self, text: str, soup) -> List[str]:
        """Extract client names with better filtering"""
        clients = []
        
        # Skip patterns for noise
        noise_patterns = [
            r'files patents', r'from ideation to prototype', r'are at the heart of',
            r'delivers solutions for', r'retail', r'bfsi', r'and delivers solutions'
        ]
        
        # Look for client sections
        if soup:
            client_sections = soup.find_all(['div', 'section', 'ul'], 
                class_=re.compile(r'client|customer|partner|brand|clientele|logo', re.I))
            for section in client_sections:
                section_text = section.get_text()
                # Look for company names with proper capitalization
                company_pattern = r'\b([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,3})\b'
                matches = re.findall(company_pattern, section_text)
                for match in matches:
                    clean = match.strip()
                    # Filter criteria
                    if 3 < len(clean) < 40:
                        skip_words = ['Client', 'Customer', 'Partner', 'Brand', 'Logo', 'Trusted', 
                                    'View', 'All', 'Read', 'More', 'Learn', 'About', 'Contact',
                                    'Services', 'Solutions', 'Products', 'Company', 'Our', 'The']
                        if clean not in skip_words:
                            # Check for noise patterns
                            is_noise = False
                            for pattern in noise_patterns:
                                if re.search(pattern, clean, re.IGNORECASE):
                                    is_noise = True
                                    break
                            if not is_noise:
                                clients.append(clean)
        
        # Also look in text with better patterns
        patterns = [
            r'(?:clients|customers|partners|trusted by)[:\s]+([^.\n]{10,80})',
            r'worked with\s+([^.\n]{10,80})',
            r'(?:including|such as)\s+([^.\n]{10,80})'
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                # Split by commas, "and", "&"
                names = re.split(r',\s*|\s+and\s+|\s*&\s*', match)
                for name in names:
                    clean = name.strip()
                    # Filter criteria
                    if 3 < len(clean) < 40:
                        skip_words = ['clients', 'customers', 'partners', 'include', 'trusted', 
                                    'more', 'view', 'read', 'learn']
                        if not any(word in clean.lower() for word in skip_words):
                            # Check for noise patterns
                            is_noise = False
                            for pattern in noise_patterns:
                                if re.search(pattern, clean, re.IGNORECASE):
                                    is_noise = True
                                    break
                            if not is_noise:
                                clients.append(clean)
        
        return list(set(clients))
