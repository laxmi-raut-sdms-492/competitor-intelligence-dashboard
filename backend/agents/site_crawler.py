"""
Site Crawler - reads the important pages of one company website.

How pages are found:
  1. The homepage's own links (menus, footer)
  2. The site's sitemap (sitemap.xml, or the one named in robots.txt)
  3. Links on important pages (e.g. each service under /services/)

Only important pages are read (services, products, about, industries, case
studies, clients, careers, team, contact). Blogs, news, legal pages, logins,
files, etc. are skipped. Pages the site forbids in robots.txt are skipped.
Blog articles linked from a menu (e.g. /how-to-hire-developers) are spotted by
what the page says about itself (WordPress "single-post", BlogPosting / NewsArticle
data) and skipped too, except case studies. og:type "article" is NOT used: SEO
plugins put it on ordinary pages too.

When the site refuses a page because of too many requests (429 / 503), it is tried
once more after a short wait. Pages still refused are counted (blocked_urls), so
the company page can say some details may be missing. After the first refusal the
crawl slows down (one page at a time, SLOW_PAUSE apart); after STOP_AFTER_REFUSED
refusals in a row it stops, instead of knocking on every remaining page.

Reading order is a mix: one page of each kind first (services, about, industries,
case studies...), then a second of each, and so on. So if a site cuts us off early,
we still have the important kinds of pages, not only service pages.

Limits per website: MAX_PAGES pages or TIME_BUDGET seconds, whichever comes first.

Websites that build their content with JavaScript: when a page comes back nearly
empty, it is opened again in a hidden Chrome browser (Playwright, using the Chrome
installed on this machine) and read after the JavaScript has run.
"""

import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser

import atexit
import logging
import threading
from concurrent.futures import ThreadPoolExecutor as _SingleThread

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# Live progress of each website being read, for loading screens (e.g. Compare):
# start url -> {"read": pages read, "expected": best guess of the total, "stage": "reading" / "ai" / "done"}
_progress: Dict[str, Dict] = {}
_progress_lock = threading.Lock()


def report_progress(url: str, **fields) -> None:
    with _progress_lock:
        _progress.setdefault(url, {"read": 0, "expected": 0, "stage": "reading"}).update(fields)


def get_progress(url: str) -> Optional[Dict]:
    with _progress_lock:
        entry = _progress.get(url)
        return dict(entry) if entry else None


def clear_progress(url: str) -> None:
    with _progress_lock:
        _progress.pop(url, None)

MAX_PAGES = 30
TIME_BUDGET = 30      # seconds per website
PAGE_TIMEOUT = 10     # seconds per page
WORKERS = 4           # pages fetched at the same time (kept low to be polite)
RETRY_WAIT = 3        # seconds to wait before asking again for a page refused with 429 / 503
BLOCKED_STATUS = (401, 403, 429, 503)
RETRY_STATUS = (429, 503)
STOP_AFTER_REFUSED = 3   # refusals in a row: the site is blocking us, stop asking
SLOW_PAUSE = 1.5         # after the first refusal: one page at a time, this many seconds apart
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

# Page kind -> words that appear in its address. Order = reading priority.
PAGE_KINDS: List[Tuple[str, List[str]]] = [
    ('services', ['services', 'service', 'solutions', 'solution', 'what-we-do', 'offerings',
                  'capabilities', 'expertise']),
    ('products', ['products', 'product', 'platform']),
    ('about', ['about', 'about-us', 'company', 'who-we-are', 'our-story', 'overview']),
    ('industries', ['industries', 'industry', 'sectors', 'verticals']),
    ('clients', ['case-studies', 'case-study', 'casestudies', 'portfolio', 'our-work', 'work',
                 'clients', 'customers', 'success-stories', 'testimonials']),
    ('technology', ['technologies', 'technology', 'tech-stack']),
    ('team', ['team', 'our-team', 'people', 'leadership']),
    ('careers', ['careers', 'career', 'jobs', 'join-us']),
    ('contact', ['contact', 'contact-us', 'locations', 'offices']),
]
KIND_PRIORITY = {kind: i for i, (kind, _) in enumerate(PAGE_KINDS)}
# Fair share of the page limit per kind, so e.g. 50 service pages can't crowd out
# case studies. Leftover room is used by whatever is still waiting.
KIND_QUOTA = {'services': 10, 'products': 5, 'about': 3, 'industries': 3, 'clients': 5,
              'technology': 1, 'team': 1, 'careers': 1, 'contact': 1}

# Language folders such as /pt-br/ or /de/. Pages in another language than the
# homepage are skipped, so translated copies don't use up the page limit.
LANGUAGE_CODES = {'en', 'es', 'pt', 'de', 'fr', 'it', 'nl', 'ja', 'zh', 'ko', 'ru', 'ar', 'pl',
                  'sv', 'tr', 'he', 'hi', 'id', 'th', 'vi', 'cs', 'da', 'fi', 'no', 'nb', 'ro',
                  'hu', 'el', 'uk', 'ms', 'bn', 'ta', 'te', 'mr'}


def language_folder(url: str) -> Optional[str]:
    """'/en-in/services' -> 'en-in', '/de/about' -> 'de', '/services' -> None."""
    first = (urlparse(url).path.strip('/').split('/') or [''])[0].lower().replace('_', '-')
    if re.split(r'-', first)[0] in LANGUAGE_CODES and re.fullmatch(r'[a-z]{2}(?:-[a-z]{2,4})?', first):
        return first
    return None

# Address parts that mean "not useful company info"
SKIP_PARTS = {
    'blog', 'blogs', 'news', 'press', 'media', 'events', 'event', 'webinar', 'webinars',
    'podcast', 'podcasts', 'article', 'articles', 'insights', 'resources', 'whitepapers',
    'privacy', 'privacy-policy', 'terms', 'terms-of-use', 'terms-and-conditions', 'cookie',
    'cookies', 'cookie-policy', 'legal', 'disclaimer', 'gdpr', 'sitemap',
    'login', 'signin', 'sign-in', 'signup', 'register', 'account', 'cart', 'checkout',
    'tag', 'tags', 'category', 'categories', 'author', 'feed', 'search', 'wp-admin',
    'wp-content', 'wp-json', 'cdn-cgi', 'accessibility', 'compliance',
}
SKIP_EXTENSIONS = ('.pdf', '.jpg', '.jpeg', '.png', '.gif', '.svg', '.webp', '.zip', '.mp4',
                   '.mp3', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.xml', '.json',
                   '.css', '.js', '.ico')


def page_kind(url: str) -> Optional[str]:
    """Which kind of important page this address is, or None if it is not one."""
    path = urlparse(url).path.lower().strip('/')
    if not path:
        return 'home'
    parts = [p for p in re.split(r'[/]', path) if p]
    if any(p in SKIP_PARTS for p in parts) or re.search(r'/page/\d+|/\d{4}/\d{2}/', '/' + path):
        return None
    if path.endswith(SKIP_EXTENSIONS):
        return None
    if any(p.endswith(('-policy', '-notice')) for p in parts):
        return None
    # 1st: an exact section name, most specific (last) first: /company/careers -> careers,
    #      /clients/financial-services -> clients
    for part in reversed(parts):
        for kind, words in PAGE_KINDS:
            if part in words:
                return kind
    # 2nd: names like "mobile-app-development-services"
    for part in reversed(parts):
        for kind, words in PAGE_KINDS:
            if any(part.startswith(w + '-') or part.endswith('-' + w) for w in words):
                return kind
    return None


BLOCK_PAGE = re.compile(r'captcha|just a moment|attention required|access denied|verify (?:that )?you are (?:a )?human'
                        r'|are you a robot|security check|request blocked|bot protection', re.I)


class SiteBlockedError(Exception):
    """The website shows a bot-protection / captcha page instead of its content."""


# A page with less visible text than this is probably built by JavaScript
MIN_TEXT_CHARS = 500
BROWSER_PAGE_TIMEOUT = 15  # seconds


class BrowserRenderer:
    """One hidden Chrome shared by all crawls. Playwright must be used from the thread
    that started it, so every page is opened on one dedicated thread, one at a time."""

    def __init__(self):
        self._thread = _SingleThread(max_workers=1, thread_name_prefix='browser')
        self._playwright = None
        self._browser = None
        self._unavailable = False
        self._lock = threading.Lock()
        atexit.register(self.close)

    def _start(self):
        from playwright.sync_api import sync_playwright
        self._playwright = sync_playwright().start()
        try:
            self._browser = self._playwright.chromium.launch(channel='chrome', headless=True)
        except Exception:
            # No Chrome installed: use Playwright's own Chromium if it was downloaded
            self._browser = self._playwright.chromium.launch(headless=True)

    def _render(self, url: str) -> Optional[Tuple[str, str]]:
        if self._unavailable:
            return None
        try:
            if not self._browser:
                self._start()
            page = self._browser.new_page(user_agent=USER_AGENT)
            try:
                try:
                    page.goto(url, wait_until='networkidle', timeout=BROWSER_PAGE_TIMEOUT * 1000)
                except Exception:
                    pass  # slow pages: use whatever has loaded so far
                return page.content(), page.url
            finally:
                page.close()
        except Exception as e:
            self._unavailable = True
            logger.warning(f"Hidden browser not available, JavaScript sites will give less data: {e}")
            return None

    def render(self, url: str, timeout: float = BROWSER_PAGE_TIMEOUT + 10) -> Optional[Tuple[str, str]]:
        """Returns (html, final_url) after JavaScript has run, or None if it takes longer than timeout."""
        if self._unavailable:
            return None
        future = self._thread.submit(self._render, url)
        try:
            return future.result(timeout=timeout)
        except Exception:
            future.cancel()   # still queued behind other pages: drop it
            return None

    def close(self):
        def _close():
            try:
                if self._browser:
                    self._browser.close()
                if self._playwright:
                    self._playwright.stop()
            except Exception:
                pass
        try:
            self._thread.submit(_close).result(timeout=10)
        except Exception:
            pass


browser = BrowserRenderer()


# ------------------------------------------------------------------ #
# The site's own list of services
# ------------------------------------------------------------------ #
# A heading/menu label that introduces a list of services, e.g. "Services",
# "Our Solutions", "What we do", "Complete TallyPrime ERP Services in Pune"
SERVICE_LABEL = re.compile(r'\b(services?|solutions?|what we do|what we offer|offerings?|capabilities|expertise)\b', re.I)
# A menu item must BE the label ("Services", "Our Solutions"), not just mention it
SERVICE_MENU_LABEL = re.compile(r'^\s*(?:our |all |key |core )?(?:services?|solutions?|what we do|what we offer|'
                                r'offerings?|capabilities|expertise)\s*[▾▼⌄›>+]?\s*$', re.I)
# Buttons / calls to action, not services: "Book a discovery workshop", "Read the case study"
CTA_START = re.compile(r'^(?:request|book|read|download|schedule|get|contact|talk|watch|try|start|see|view|'
                       r'learn|explore|discover|join|subscribe|apply|sign|call|email|chat|visit|check)\b', re.I)
# Link texts that are never a service (compared as the whole text, not words inside it)
JUNK_LINK_TEXT = {
    'home', 'about', 'about us', 'contact', 'contact us', 'blog', 'news', 'careers', 'jobs', 'login',
    'log in', 'sign in', 'sign up', 'register', 'read more', 'learn more', 'know more', 'view all',
    'view more', 'see all', 'see more', 'explore', 'explore more', 'discover more', 'get started',
    'get in touch', 'book a demo', 'request a demo', 'talk to expert', 'talk to an expert', 'whatsapp',
    'call us', 'email us', 'faq', 'faqs', 'privacy policy', 'terms', 'sitemap', 'menu', 'search',
    'services', 'our services', 'solutions', 'our solutions', 'all services', 'what we do', 'more',
    'industries', 'case studies', 'portfolio', 'team', 'our team', 'resources', 'insights', 'company',
    'all', 'products', 'our products', 'hire us', 'hire', 'pricing', 'demo', 'partners', 'clients',
    'career', 'gallery', 'why choose us', 'why us', 'testimonials', 'events', 'awards', 'media',
    'press', 'our story', 'mission', 'vision', 'values', 'leadership', 'locations', 'support',
}


def link_label(a) -> str:
    text = re.sub(r'\s+', ' ', a.get_text(' ', strip=True))
    # "Explore technology advisory" -> "technology advisory"
    text = re.sub(r'^(?:explore|discover|learn more about|view|see|read about)\s+', '', text, flags=re.I)
    # Menu cards often hold "Name" + "one-line description": keep just the name
    if len(text) > 40:
        strings = [s.strip() for s in a.stripped_strings if s.strip()]
        if len(strings) > 1 and 3 <= len(strings[0]) <= 60:
            text = strings[0]
    return text.strip(' →›»>-–|↗')


def find_service_links(soup: BeautifulSoup, page_url: str) -> List[Tuple[str, str]]:
    """Links the site itself lists as its services: the group of links under a
    "Services"/"Solutions"/"What we do" menu item, heading or footer column.
    Returns [(url, label)], e.g. ('https://x.com/best-tally-partner/tally-amc', 'Tally AMC Services')."""
    host = urlparse(page_url).netloc.lower().removeprefix('www.')
    found: Dict[str, str] = {}

    def usable_links(container):
        links = []
        for a in container.find_all('a', href=True):
            href = a['href'].strip()
            if href.startswith(('mailto:', 'tel:', 'javascript:', '#')):
                continue
            url = urljoin(page_url, href)
            if urlparse(url).netloc.lower().removeprefix('www.') != host:
                continue
            label = link_label(a)
            if 3 <= len(label) <= 80 and label.lower() not in JUNK_LINK_TEXT and not CTA_START.match(label) \
                    and urlparse(url).path.strip('/') and not _is_skipped_path(url) \
                    and page_kind(url) not in ('industries', 'clients', 'about', 'careers', 'contact', 'team'):
                links.append((url.split('#')[0], label))
        return links

    def is_label(el):
        text = el.get_text(' ', strip=True)
        if el.name in ('div', 'section'):
            # A block whose id/class names it as the services list: id="services", class="our-solutions"
            names = [el.get('id', '')] + (el.get('class') or [])
            return any(re.fullmatch(r'(?:our[-_]?|home[-_]?)?(?:services?|solutions?|offerings?)(?:[-_](?:section|list|grid|wrap(?:per)?|area|block))?',
                                    str(v), re.I) for v in names)
        if el.name.startswith('h'):
            return len(text) <= 80 and bool(SERVICE_LABEL.search(text))      # "Complete ERP Services in Pune"
        return len(text) <= 30 and bool(SERVICE_MENU_LABEL.match(text))      # menu item "Services"

    labels = [el for el in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'a', 'button', 'span', 'strong', 'div', 'section'])
              if is_label(el)]

    for el in labels:
        in_menu = el.find_parent(['nav', 'header']) is not None
        if el.name in ('div', 'section'):
            candidates = [el]
        elif in_menu:
            # A menu item: only its own dropdown, never the whole menu bar
            item = el.find_parent('li')
            candidates = [item] if item else []
        else:
            candidates = list(el.parents)[:5]
        for container in candidates:
            if container is None or container.name in ('body', 'html', 'main', '[document]'):
                break
            links = usable_links(container)
            if len(container.find_all('a', href=True)) > 40:
                break                       # too broad: this is a whole page area, not a services list
            if len(links) >= 2:
                for url, label in links:
                    found.setdefault(url, label)
                break
    return list(found.items())


def _is_skipped_path(url: str) -> bool:
    path = urlparse(url).path.lower().strip('/')
    parts = [p for p in path.split('/') if p]
    return (any(p in SKIP_PARTS for p in parts) or path.endswith(SKIP_EXTENSIONS)
            or any(p.endswith(('-policy', '-notice')) for p in parts))


ARTICLE_SCHEMA = re.compile(r'"@type"\s*:\s*\[?\s*"(?:BlogPosting|NewsArticle)"')


def is_blog_article(soup: BeautifulSoup) -> bool:
    """True if the page says it is a blog post / news article.
    WordPress marks the page type on <body>: "single-post" for a blog post, "page" for an ordinary page.
    Other sites: BlogPosting / NewsArticle data. (og:type "article" and plain "Article" data are not
    used: SEO plugins such as Rank Math put them on service pages too.)"""
    body = soup.find('body')
    classes = (body.get('class') or []) if body else []
    if 'single-post' in classes:
        return True
    if 'page' in classes:
        return False
    return any(ARTICLE_SCHEMA.search(tag.string or '') for tag in soup.find_all('script', type='application/ld+json'))


def clean_text(soup: BeautifulSoup) -> str:
    """Visible text only: scripts, styles and hidden code are removed first."""
    for tag in soup(['script', 'style', 'noscript', 'template', 'svg', 'iframe']):
        tag.decompose()
    return re.sub(r'\s+', ' ', soup.get_text(' ')).strip()


class SiteCrawler:
    def __init__(self, start_url: str, log=print):
        self.start_url = start_url if urlparse(start_url).scheme else 'https://' + start_url
        self.progress_key = start_url      # the address as given: loading screens look it up by this
        self.host = self._bare_host(urlparse(self.start_url).netloc)
        self.log = log
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': USER_AGENT})
        self.robots: Optional[RobotFileParser] = None

    @staticmethod
    def _bare_host(netloc: str) -> str:
        return netloc.lower().split(':')[0].removeprefix('www.')

    def _same_site(self, url: str) -> bool:
        return self._bare_host(urlparse(url).netloc) == self.host

    def _normalize(self, url: str) -> str:
        url, _ = urldefrag(url)
        parsed = urlparse(url)
        path = parsed.path.rstrip('/') or '/'
        return f"{parsed.scheme}://{parsed.netloc.lower()}{path}"

    def _allowed(self, url: str) -> bool:
        try:
            return self.robots.can_fetch(USER_AGENT, url) if self.robots else True
        except Exception:
            return True

    # -------------------------------------------------------------- #
    def crawl(self) -> List[Dict]:
        """Read the website. Returns pages: {url, kind, title, description, soup, text}."""
        started = time.monotonic()
        self.deadline = started + TIME_BUDGET
        self.blocked_urls: List[str] = []     # pages the site refused (too many requests / forbidden)
        self.skipped_articles: List[str] = []  # blog articles found in menus, not read
        home = self._fetch(self.start_url)
        if not home:
            status = getattr(self, '_last_status', None)
            if status in BLOCKED_STATUS:
                raise SiteBlockedError(f"This website blocks automated reading (error {status})")
            return []
        if len(home['text']) < 3000 and BLOCK_PAGE.search(home['title'] + ' ' + home['text'][:1000]):
            raise SiteBlockedError("This website blocks automated reading (it shows a captcha / bot check)")
        home['kind'] = 'home'
        # Follow a redirect such as example.com -> www.example.in
        self.host = self._bare_host(urlparse(home['url']).netloc)
        self.home_lang = home.get('lang') or (language_folder(home['url']) or 'en').split('-')[0]
        # Only read the homepage's own language/region folder (or none): skips /pt-br/, /en-us/ copies
        self.home_folder = language_folder(home['url'])
        pages = [home]
        report_progress(self.progress_key, read=1, expected=1, stage="reading")
        seen = {self._normalize(home['url']), self._normalize(self.start_url)}
        read_urls = {self._normalize(home['url'])}   # final addresses after redirects

        self._load_robots(home['url'])
        candidates: Dict[str, str] = {}   # url -> kind
        self._add_service_links(home, candidates, seen)
        self._add_links(home, candidates, seen)
        for url in self._sitemap_urls(home['url'], started):
            self._add_candidate(url, candidates, seen)

        pool = ThreadPoolExecutor(max_workers=WORKERS)
        retried = set()
        refused_in_a_row = 0
        slow = False   # the site has refused a page: be gentler
        try:
            running = {}   # future -> (url, kind)
            while len(pages) < MAX_PAGES and time.monotonic() - started < TIME_BUDGET \
                    and refused_in_a_row < STOP_AFTER_REFUSED:
                # Start the most important pages first
                while candidates and len(running) + len(pages) < MAX_PAGES \
                        and len(running) < (1 if slow else WORKERS) and refused_in_a_row < STOP_AFTER_REFUSED:
                    taken = Counter([p['kind'] for p in pages] + [k for _, k in running.values()])
                    def order(u):
                        # a mix: the kind with the fewest pages so far goes next (one of each kind first)
                        kind = candidates[u]
                        over_quota = taken[kind] >= KIND_QUOTA.get(kind, 1)
                        return (over_quota, taken[kind], KIND_PRIORITY[kind], u.count('/'), len(u))
                    url = min(candidates, key=order)
                    kind = candidates.pop(url)
                    seen.add(url)
                    running[pool.submit(self._get, url, SLOW_PAUSE if slow else 0)] = (url, kind)
                if not running:
                    break
                remaining = TIME_BUDGET - (time.monotonic() - started)
                done, _ = wait(running, timeout=max(remaining, 0.1), return_when=FIRST_COMPLETED)
                if not done:
                    break
                for future in done:
                    url, kind = running.pop(future)
                    page, status = future.result()
                    if not page and status in BLOCKED_STATUS:
                        slow = True
                        time_left = TIME_BUDGET - (time.monotonic() - started)
                        if status in RETRY_STATUS and url not in retried and time_left > RETRY_WAIT + PAGE_TIMEOUT / 2:
                            retried.add(url)
                            running[pool.submit(self._get, url, RETRY_WAIT)] = (url, kind)
                        else:
                            self.blocked_urls.append(url)
                            refused_in_a_row += 1
                        continue
                    if page:
                        refused_in_a_row = 0
                    if not page or not self._same_site(page['url']):
                        continue
                    if page.get('is_article') and kind != 'clients':   # a blog post, not a company page
                        self.skipped_articles.append(page['url'])
                        continue
                    if page.get('lang') and page['lang'] != self.home_lang:
                        continue
                    final_url = self._normalize(page['url'])
                    if final_url in read_urls:      # two links that lead to the same page
                        continue
                    read_urls.add(final_url)
                    seen.add(final_url)
                    page['kind'] = kind
                    pages.append(page)
                    # Best guess of the total: pages read + loading + still waiting (max MAX_PAGES)
                    report_progress(self.progress_key, read=len(pages),
                                    expected=min(MAX_PAGES, len(pages) + len(running) + len(candidates)))
                    if kind == 'services':
                        self._add_service_links(page, candidates, seen)
                    # Important pages often link to sub-pages (e.g. each service)
                    self._add_links(page, candidates, seen)
        finally:
            # Don't wait for pages still loading when time is up
            pool.shutdown(wait=False, cancel_futures=True)

        report_progress(self.progress_key, read=len(pages), expected=len(pages))   # exact now
        rendered = sum(1 for p in pages if p.get('rendered'))
        self.log(f"Read {len(pages)} pages from {self.host} in {time.monotonic() - started:.1f}s"
                 + (f" ({rendered} needed the hidden browser)" if rendered else "")
                 + (f", skipped {len(self.skipped_articles)} blog articles" if self.skipped_articles else "")
                 + (f", {len(self.blocked_urls)} pages refused by the site" if self.blocked_urls else ""))
        return pages

    # -------------------------------------------------------------- #
    def _add_service_links(self, page: Dict, candidates: Dict[str, str], seen: set):
        """Pages the site lists under its own Services menu/section are service pages,
        even if the address doesn't say so (e.g. /best-tally-partner/tally-amc)."""
        page['service_links'] = find_service_links(page['soup'], page['url'])
        for url, _ in page['service_links']:
            self._add_candidate(url, candidates, seen, kind='services')

    def _add_candidate(self, url: str, candidates: Dict[str, str], seen: set, kind: Optional[str] = None):
        if not url or not url.startswith(('http://', 'https://')) or not self._same_site(url):
            return
        url = self._normalize(url)
        if kind and candidates.get(url) not in (None, kind) and url not in seen:
            candidates[url] = kind          # the site's own Services menu wins over the address guess
            return
        if url in seen or url in candidates:
            return
        if kind:
            if not _is_skipped_path(url) and language_folder(url) == getattr(self, 'home_folder', None) \
                    and self._allowed(url):
                candidates[url] = kind
            return
        if language_folder(url) != getattr(self, 'home_folder', None):
            return
        kind = page_kind(url)
        if kind and kind != 'home' and self._allowed(url):
            candidates[url] = kind

    def _add_links(self, page: Dict, candidates: Dict[str, str], seen: set):
        for a in page['soup'].find_all('a', href=True):
            href = a['href'].strip()
            if href.startswith(('mailto:', 'tel:', 'javascript:', '#')):
                continue
            self._add_candidate(urljoin(page['url'], href), candidates, seen)

    def _fetch(self, url: str) -> Optional[Dict]:
        page, self._last_status = self._get(url)
        return page

    def _get(self, url: str, wait_first: float = 0) -> Tuple[Optional[Dict], Optional[int]]:
        """(page or None, HTTP status). wait_first: pause before asking (a retry after 429 / 503)."""
        if wait_first:
            time.sleep(wait_first)
        status = None
        try:
            resp = self.session.get(url, timeout=PAGE_TIMEOUT)
            status = resp.status_code
            if not resp.encoding or resp.encoding.lower() == 'iso-8859-1':
                resp.encoding = resp.apparent_encoding or 'utf-8'   # avoids "â\x86\x92" instead of "→"
            if resp.status_code != 200 or 'html' not in resp.headers.get('Content-Type', 'text/html'):
                return None, status
            page = self._parse(resp.text, resp.url)
            # Nearly empty: the content is probably built by JavaScript, so use the hidden browser
            time_left = getattr(self, 'deadline', time.monotonic() + TIME_BUDGET) - time.monotonic()
            if len(page['text']) < MIN_TEXT_CHARS and '<script' in resp.text.lower() and time_left > 5:
                rendered = browser.render(url, timeout=time_left)
                if rendered:
                    browser_page = self._parse(*rendered)
                    if len(browser_page['text']) > len(page['text']):
                        browser_page['rendered'] = True
                        return browser_page, status
            return page, status
        except Exception:
            return None, status

    @staticmethod
    def _parse(html: str, url: str) -> Dict:
        soup = BeautifulSoup(html, 'html.parser')
        meta = soup.find('meta', attrs={'name': 'description'})
        title = soup.title.get_text(strip=True) if soup.title else ''
        description = meta.get('content', '') if meta else ''
        # Links must be read before clean_text() removes tags; keep a full copy for them
        link_soup = BeautifulSoup(html, 'html.parser')
        html_tag = soup.find('html')
        lang = (html_tag.get('lang') or '').split('-')[0].lower() if html_tag else ''
        is_article = is_blog_article(soup)
        text = clean_text(soup)
        return {'url': url, 'title': title, 'description': description,
                'lang': lang or None, 'soup': link_soup, 'text': text, 'is_article': is_article}

    def _load_robots(self, home_url: str):
        robots_url = urljoin(home_url, '/robots.txt')
        try:
            resp = self.session.get(robots_url, timeout=5)
            if resp.status_code == 200:
                rp = RobotFileParser()
                rp.parse(resp.text.splitlines())
                self.robots = rp
                self._robots_sitemaps = re.findall(r'(?im)^\s*sitemap:\s*(\S+)', resp.text)
                return
        except Exception:
            pass
        self._robots_sitemaps = []

    def _sitemap_urls(self, home_url: str, started: float) -> List[str]:
        """Page addresses from the sitemap. Follows a sitemap index one level down."""
        to_read = list(dict.fromkeys(getattr(self, '_robots_sitemaps', []) + [urljoin(home_url, '/sitemap.xml')]))
        found: List[str] = []
        read = 0
        while to_read and read < 6 and time.monotonic() - started < TIME_BUDGET / 3:
            sitemap_url = to_read.pop(0)
            read += 1
            try:
                resp = self.session.get(sitemap_url, timeout=5)
                if resp.status_code != 200:
                    continue
                root = ET.fromstring(resp.content)
            except Exception:
                continue
            locs = [el.text.strip() for el in root.iter() if el.tag.endswith('loc') and el.text]
            if root.tag.endswith('sitemapindex'):
                # Prefer page/service sitemaps over post/blog/product-catalogue ones
                locs.sort(key=lambda u: (any(w in u.lower() for w in ('post', 'blog', 'news', 'tag', 'category', 'author')), len(u)))
                to_read.extend(locs[:5])
            else:
                found.extend(locs)
        return found
