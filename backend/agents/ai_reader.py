"""
AI reading of a company's website (used by Analyze).

The pages already read by site_crawler.py are turned into plain text (most
important pages first) and an AI model pulls out the company's details.

  1st choice: Gemini Flash Lite with all pages        ("gemini")
  2nd choice: Gemma with a shorter version of the text ("gemma")
  otherwise:  None -> the non-AI rules are used        ("basic")

Every list item the AI returns is checked against the page text; anything that
isn't actually on the pages is dropped, so the AI can't invent services or clients.
"""

import re
from typing import Dict, List, Optional, Tuple

from . import llm_client

FULL_TEXT_CHARS = 600_000    # ~150k tokens: every page read whole, start to end (Gemini: 250k tokens/minute)
SHORT_TEXT_CHARS = 24_000    # ~6k tokens: fits Gemma's 16k tokens/minute with room for the answer
PAGE_CHARS = 8_000           # longest text used from one page in the short (Gemma) version

KIND_ORDER = ['home', 'services', 'products', 'about', 'industries', 'clients',
              'technology', 'team', 'careers', 'contact']

PROMPT = """You are reading the website of a company called "{name}" ({url}).
Below is the text of its important pages. Extract facts about THIS company.

Rules:
- Use ONLY information stated in the text. Never guess or use outside knowledge.
- If something is not stated, use an empty list [] or null.
- Keep names short and as written on the site.
- List EVERY item you find. Do not summarise, shorten the list, or merge items.

Return JSON only, exactly in this shape:
{{
  "description": "1-2 factual sentences on what the company does and for whom",
  "business_type": "short phrase, e.g. 'AI software development company' or 'Tally accounting software reseller'",
  "services": ["services the company itself offers, 2-6 words each"],
  "products": ["named products or platforms the company sells"],
  "clients": ["names of client companies or organisations it has worked for (not people, not technology vendors)"],
  "technologies": ["specific technologies, programming languages, frameworks, cloud platforms and tools it uses or offers"],
  "industries": ["industries or sectors it serves, e.g. Healthcare, Real Estate, E-commerce (not customer sizes like startups, small businesses or enterprises)"],
  "founded_year": "4-digit year if stated, else null",
  "founders": ["FULL names (first and last name) of founders / CEO if stated"]
}}

WEBSITE TEXT:
{text}
"""

STOPWORDS = {'and', 'the', 'for', 'with', 'of', 'to', 'in', 'on', 'a', 'an', 'our', 'your', '&', 'services',
             'service', 'solutions', 'solution', 'development', 'company', 'pvt', 'ltd', 'inc'}


def build_site_text(pages: List[Dict], max_chars: int, whole_pages: bool = False) -> str:
    """Readable text of the pages, most important kinds first.
    whole_pages: every page from start to end (sections near the bottom, like "Industries", are kept);
    otherwise each page is capped so the short version fits."""
    ordered = sorted(pages, key=lambda p: KIND_ORDER.index(p['kind']) if p['kind'] in KIND_ORDER else 99)
    per_page = max_chars if whole_pages else max(min(PAGE_CHARS, max_chars // max(len(ordered), 1) * 2), 1500)
    chunks, total = [], 0
    for p in ordered:
        menu = [label for _, label in p.get('service_links', [])]
        chunk = f"=== {p['kind'].upper()} PAGE: {p['url']}\nTitle: {p.get('title', '')}\n"
        if p.get('description'):
            chunk += f"Description: {p['description']}\n"
        if menu:
            chunk += "Services menu: " + "; ".join(menu) + "\n"
        chunk += p['text'][:per_page] + "\n"
        if total + len(chunk) > max_chars:
            chunk = chunk[:max_chars - total]
        chunks.append(chunk)
        total += len(chunk)
        if total >= max_chars:
            break
    return "\n".join(chunks)


def _words(text: str) -> List[str]:
    return [w for w in re.findall(r'[a-z0-9][a-z0-9+#.]*', text.lower()) if w not in STOPWORDS and len(w) > 1]


def _on_page(item: str, source: str) -> bool:
    """True if the item is really on the pages: most of its words appear in the text."""
    words = _words(item)
    if not words:
        return False
    found = sum(1 for w in words if w.strip('.') in source)
    return found / len(words) >= 0.6


def _clean_list(values, source: str, limit: int, max_words: int = 8) -> List[str]:
    result, seen = [], set()
    for v in values if isinstance(values, list) else []:
        if not isinstance(v, str):
            continue
        v = re.sub(r'\s+', ' ', v).strip(' ,-').rstrip('.')     # keep a leading dot: ".NET"
        key = v.lower()
        if 2 <= len(v) <= 80 and len(v.split()) <= max_words and key not in seen and _on_page(v, source):
            seen.add(key)
            result.append(v)
    return result[:limit]


def read_company(pages: List[Dict], company_name: str, url: str) -> Tuple[Optional[Dict], str]:
    """AI reading of the website. Returns (details or None, reader used)."""
    if not llm_client.available() or not pages:
        return None, "basic"

    answer, reader = None, "basic"
    if llm_client.reader_requests_left() > 0:
        text = build_site_text(pages, FULL_TEXT_CHARS, whole_pages=True)
        answer = llm_client.ask_reader(PROMPT.format(name=company_name, url=url, text=text), max_output_tokens=3000)
        reader = "gemini"
    if not isinstance(answer, dict):
        text = build_site_text(pages, SHORT_TEXT_CHARS)
        answer = llm_client._ask_gemma_only(PROMPT.format(name=company_name, url=url, text=text),
                                            max_output_tokens=2048, max_wait=60)
        reader = "gemma"
    if not isinstance(answer, dict):
        return None, "basic"

    # Check everything against what the pages really say
    source = " ".join(re.sub(r'\s+', ' ', p['text']).lower() for p in pages)
    source += " " + " ".join(label.lower() for p in pages for _, label in p.get('service_links', []))
    own = company_name.lower()

    year = str(answer.get('founded_year') or '').strip()
    details = {
        "description": str(answer.get('description') or '').strip()[:600],
        "business_type": str(answer.get('business_type') or '').strip()[:80],
        "services": _clean_list(answer.get('services'), source, 30),
        "products": _clean_list(answer.get('products'), source, 15, max_words=6),
        "clients": [c for c in _clean_list(answer.get('clients'), source, 20, max_words=6)
                    if c.lower() not in own and own not in c.lower()],
        "technologies": _clean_list(answer.get('technologies'), source, 20, max_words=4),
        "industries": _clean_list(answer.get('industries'), source, 12, max_words=5),
        "founded_year": year if re.fullmatch(r'(1[89]|20)\d\d', year) and year in source else None,
        "founders": _clean_list(answer.get('founders'), source, 3, max_words=5),
    }
    return details, reader
