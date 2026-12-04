"""
Basic company info from Google (through Serper): founded year, employee range,
founder/CEO, headquarters and type of business.

Many company websites don't state these, but Google's results do: LinkedIn,
company-registry sites (Tracxn, Zauba, Tofler), JustDial, Crunchbase, etc.
One search per company. Only results that name the same company are used, and
when sources disagree the value most of them give wins.

Needs SERPER_API_KEY (see backend/.env). Without it, nothing is looked up.
"""

import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

from concurrent.futures import ThreadPoolExecutor

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

SERPER_URL = "https://google.serper.dev/search"

# Sites whose short result text reliably describes a company's facts
TRUSTED_SITES = (
    'linkedin.com', 'tracxn.com', 'zaubacorp.com', 'tofler.in', 'crunchbase.com', 'justdial.com',
    'ambitionbox.com', 'wikipedia.org', 'signalhire.com', 'zoominfo.com', 'glassdoor.com',
    'glassdoor.co.in', 'owler.com', 'rocketreach.co', 'pitchbook.com', 'craft.co', 'cbinsights.com',
    'dnb.com', 'instafinancials.com', 'thecompanycheck.com', 'falconebiz.com', 'indiafilings.com',
)

NAME = r"(?:Mr\.?|Ms\.?|Mrs\.?|Dr\.?)?\s*([A-Z][a-z]+(?:\s+[A-Z]\.?)?(?:\s+[A-Z][a-z]+){1,2})"

FOUNDED_PATTERNS = [
    r'\bFounded\s*:?\s*(?:in\s+)?(\d{4})\b',
    r'\bYear\s+founded\s*:?\s*(\d{4})\b',
    r'\bincorporated\s+(?:on|in)\s+(?:[A-Z][a-z]{2,8}\.?\s+\d{1,2},?\s+|\d{1,2}\s+[A-Z][a-z]{2,8},?\s+)?(\d{4})\b',
    r'\b(?:established|founded)\s+in\s+(\d{4})\b',
    r'\bDate\s+of\s+Incorporation\s*:?\s*(?:\d{1,2}[-/ ][A-Za-z0-9]{2,9}[-/ ])?(\d{4})\b',
]
# Only clear statements of company size. Not "Reviews by 8 Employees" (that counts reviewers).
EMPLOYEE_PATTERNS = [
    r'\bCompany\s+size\s*[:,]?\s*([\d,]+\s*[-–]\s*[\d,]+|[\d,]+\+?)\s*employees\b',
    r'\b(?<!by\s)([\d,]+\s*[-–]\s*[\d,]+)\s*employees\b(?!\s*review)',
    r'\bhas\s+(?:about\s+|over\s+|more\s+than\s+)?([\d,]+\+?)\s+employees\b',
    r'\bEmployees\s*[:.]\s*([\d,]+\+?)\b',
    r'\bNumber\s+of\s+employees\s*:?\s*([\d,]+\+?)',
]
# One name, or two joined by "and" / "&" / "," ("Bill Gates and Paul Allen")
NAMES = NAME + r'(?:\s*(?:,|&|\band\b)\s*' + NAME + r')?'
FOUNDER_PATTERNS = [
    r'\b(?:Co-)?Founders?\s*(?:&|and)?\s*(?:CEO|Director|MD)?\s*[:,-]?\s*' + NAMES,
    r'\bCEO\s*[:,-]\s*' + NAME,
    NAME + r',?\s+(?:the\s+)?(?:Co-)?(?:Founder|CEO|Managing Director)\b',
    NAME + r'\.?\s*\(\s*(?:Co-)?(?:Founder|CEO|Managing Director)',          # "Prajyot S. Patil. (Founder & CEO)"
    # "founded by X", "Founded in 1975 by X and Y", "founded on April 4, 1975, by X"
    r'\b[Ff]ounded\s+(?:(?:in|on)\s+[^.;]{1,30}?\s+)?by\s+' + NAMES,
    # "Bill Gates and Paul Allen started / established Microsoft"
    NAME + r'\s+(?:and|&)\s+' + NAME + r'\s+(?:started|established|founded|co-founded|launched)\b',
    # People-profile sites: "Jane Doe - Chief Executive Officer & Founder at X", "Jane Doe | CEO|Founder at X"
    NAME + r'\s*[-–|]\s*(?:Co-)?(?:Founder|CEO|Chief Executive Officer|Managing Director)\b',
    # "Jane Doe is the Chief Executive Officer & Founder", "Jane Doe, based in Pune, is currently a CEO|Founder"
    NAME + r',?(?:\s+based in [^.|]{1,40}?,)?\s+is\s+(?:currently\s+)?(?:a|an|the)\s+(?:Co-)?(?:Founder|CEO|Chief Executive Officer|Managing Director)\b',
    # LinkedIn "About": "I'm Jane Doe, a passionate ... and the Co-founder & CEO of"
    r"\bI'?m\s+" + NAME + r",[^.|]{0,80}?\b(?:Co-)?(?:[Ff]ounder|CEO)\b",
]
HQ_PATTERNS = [
    r'\bHeadquarters?\s*(?i:address)?\s*[:,-]?\s*([A-Z0-9][^;|•·]{3,90})',
    r'\bHQ\s*[:,-]\s*([A-Z][^;|•·]{3,90})',
    r'\bRegistered\s+address\s+of\s+[^,]{3,60}\s+is\s+([A-Z0-9][^;|•·]{3,90})',
]
# Words a "name" match must not be (avoids "Founder & CEO Click Here")
NOT_NAMES = {'click', 'here', 'view', 'company', 'private', 'limited', 'pvt', 'ltd', 'solutions',
             'technologies', 'services', 'software', 'linkedin', 'india', 'founder', 'ceo', 'the',
             'principal', 'analyst', 'manager', 'engineer', 'director', 'officer', 'head', 'lead', 'senior',
             'chief', 'president', 'partner', 'executive', 'consultant', 'associate', 'vice', 'board',
             'team', 'member', 'members', 'employees', 'staff', 'about', 'our', 'meet', 'read', 'more',
             # endings that make it a company, not a person ("Neuronex Tech")
             'tech', 'labs', 'lab', 'ai', 'digital', 'systems', 'group', 'media', 'studio', 'studios',
             'ventures', 'capital', 'consulting', 'infotech', 'infosystems', 'global', 'inc', 'llp', 'llc'}


def _registered_domain(url: str) -> str:
    host = urlparse(url).netloc.lower().removeprefix('www.')
    return host


def _vote(values: List[str]) -> Optional[str]:
    """The value most sources agree on (ties: the first one seen, i.e. Google's higher result)."""
    if not values:
        return None
    counts = Counter(values)
    best = max(counts.values())
    return next(v for v in values if counts[v] == best)


def find_founders(texts: List[str], company_name: str) -> List[str]:
    """Founder/CEO names in texts ("Founder & CEO: Jane Doe", "Jane Doe (Founder)"). Most-mentioned first, max 2."""
    found = []
    for t in texts:
        for p in FOUNDER_PATTERNS:
            matches = re.findall(p, t)
            for name in (n for m in matches for n in (m if isinstance(m, tuple) else (m,)) if n):
                words = name.split()
                if not any(w.lower().strip('.') in NOT_NAMES for w in words) \
                        and name.lower() not in company_name.lower():
                    found.append(re.sub(r'\s+', ' ', name).strip())
    if not found:
        return []
    counts = Counter(found)
    top = counts.most_common(1)[0][1]
    return [n for n, c in counts.most_common() if c == top or len(counts) <= 2][:2]


def lookup_company_info(company_name: str, url: str, city: str = '') -> Dict:
    """Returns any of: founded_year, employee_range, employees_min, founders, headquarters, business_type."""
    api_key = os.getenv("SERPER_API_KEY", "").strip()
    if not api_key or not company_name or company_name == 'Unknown':
        return {}

    domain = _registered_domain(url)
    # Exact name + city (or website address) so a same-named company elsewhere isn't picked up.
    # Two searches: Google shows different facts in its result text depending on the words searched.
    where = city or domain
    queries = [f'"{company_name}" {where}',
               f'"{company_name}" {where} founded OR incorporated OR "company size"']

    def search(q):
        for attempt in range(2):          # one retry: searches can time out when many run at once
            try:
                resp = requests.post(SERPER_URL, json={"q": q, "num": 10},
                                     headers={"X-API-KEY": api_key, "Content-Type": "application/json"}, timeout=20)
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code in (401, 403):
                    return {}             # bad key / no credits: retrying won't help
            except Exception:
                pass
        return {}

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(search, queries))
    data = {"organic": [], "knowledgeGraph": None}
    seen_links = set()
    for r in responses:
        for result in r.get("organic", []):
            key = (result.get("link"), result.get("snippet"))
            if key not in seen_links:
                seen_links.add(key)
                data["organic"].append(result)
        data["knowledgeGraph"] = data["knowledgeGraph"] or r.get("knowledgeGraph")
    if not data["organic"] and not data["knowledgeGraph"]:
        return {}

    # The company must be named in a result for that result to count
    name_key = re.sub(r'\b(?:pvt|private|ltd|limited|llp|inc|llc|co|the)\b\.?', '', company_name.lower())
    name_key = re.sub(r'[^a-z0-9]+', ' ', name_key).strip()
    domain_label = domain.split('.')[0]

    def about_this_company(text: str, link: str) -> bool:
        flat = re.sub(r'[^a-z0-9]+', ' ', text.lower())
        link = link.lower()
        if domain and domain in link:
            return True                                   # the company's own site
        # A Wikipedia article titled with the company's name, when the website we searched
        # carries that same name (microsoft.com -> "Microsoft"), is about this company
        if 'wikipedia.org/wiki/' in link and len(domain_label) >= 4:
            title = re.sub(r'[^a-z0-9]+', ' ', link.split('/wiki/')[-1].split('#')[0]).strip()
            title = re.sub(r'\b(?:corporation|inc|ltd|limited|company)\b', '', title).strip()
            if title.replace(' ', '') == domain_label == name_key.replace(' ', ''):
                return True
        named = (name_key and name_key in flat) or (len(domain_label) >= 4 and domain_label in flat.replace(' ', ''))
        if not named:
            return False
        # Same name is not enough (another "AIS Solutions" may exist): it must also
        # mention the city or the website, or be the company's LinkedIn page
        return (city and city.lower() in text.lower()) or (domain and domain in text.lower()) \
            or 'linkedin.com/company' in link

    def usable_texts(results) -> List[str]:
        found = []
        for result in results:
            link = result.get("link", "")
            site = _registered_domain(link)
            text = f"{result.get('title', '')}. {result.get('snippet', '')}"
            trusted = any(site == t or site.endswith('.' + t) for t in TRUSTED_SITES) or (domain and domain in site)
            if trusted and about_this_company(text, link):
                found.append(text)
        return found

    texts = usable_texts(data.get("organic", []))

    info: Dict = {}
    kg = data.get("knowledgeGraph") or {}
    if kg and about_this_company(kg.get('title', ''), kg.get('website', '')):
        if kg.get('type'):
            info['business_type'] = kg['type']
        attrs = kg.get('attributes') or {}
        texts.extend(f"{k}: {v}" for k, v in attrs.items())

    this_year = datetime.now().year

    def years_in(texts_):
        return [y for t in texts_ for p in FOUNDED_PATTERNS for y in re.findall(p, t, re.IGNORECASE)
                if 1800 <= int(y) <= this_year]

    years = years_in(texts)
    if not years:
        # Google's result text varies between searches: one more short search, only when needed
        extra = usable_texts(search(f'"{company_name}" {where} founded').get("organic", []))
        texts.extend(extra)
        years = years_in(extra)
    if years:
        info['founded_year'] = _vote(years)

    ranges = []
    for t in texts:
        for p in EMPLOYEE_PATTERNS:
            m = re.search(p, t, re.IGNORECASE)
            if m:
                ranges.append(re.sub(r'\s*[-–]\s*', '–', m.group(1).replace(',', '')))
                break
    if ranges:
        best = _vote(ranges)
        info['employee_range'] = f"{best} employees"
        info['employees_min'] = int(re.match(r'\d+', best).group(0))

    founders = find_founders(texts, company_name)
    if not founders:
        # Like the year: one more short search, only when the first ones named no founder
        extra = usable_texts(search(f'"{company_name}" {where} founder OR "co-founder" OR CEO').get("organic", []))
        texts.extend(extra)
        founders = find_founders(extra, company_name)
    if founders:
        info['founders'] = founders

    hqs = []
    for t in texts:
        for p in HQ_PATTERNS:
            m = re.search(p, t)
            if m:
                # Stop at the next field ("... Type Privately Held") or a sentence end,
                # but not at an initial: "102, A.J. Residency" stays whole
                hq = re.split(r'\s+(?i:Type|Founded|Specialties|Industry|Company size|Website|Locations|Employees|'
                              r'Phone|Revenue|Year)\b|(?<![A-Z])\.\s|\s;', m.group(1))[0]
                hqs.append(re.sub(r'\s+', ' ', hq).strip(' ,;-'))
                break
    if kg.get('attributes', {}).get('Headquarters'):
        hqs.insert(0, kg['attributes']['Headquarters'])
    if hqs:
        info['headquarters'] = _vote(hqs)

    return info
