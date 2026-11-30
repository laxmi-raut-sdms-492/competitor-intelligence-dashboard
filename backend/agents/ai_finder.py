"""
AI check of company-finder results: does each business really match what was searched?
(e.g. a Tally accounting reseller or a training institute is not an "AI company").

One AI request per search (Gemini Flash Lite; Gemma as backup). Non-matching companies
are NOT removed: they are tagged "Not a match" with a short reason. Without an AI key,
every company stays unchecked (match = None).
"""

from typing import Dict, List

from . import llm_client

PROMPT = """A user is looking for "{company_type}" companies in "{location}".
Below are businesses found by a web search. For each one, answer: does this company
offer "{company_type}" as one of its services or products?

Rules:
- It does NOT need to be the company's main focus. A software company that also offers
  "{company_type}" work is a match.
- When the information is unclear or there is not enough of it, answer match = true.
- Answer match = false ONLY when it is clearly a different kind of business, for example:
  a directory or listing site, a blog or news site, a job site, a reseller of an unrelated
  product, a training institute that only teaches the subject, or a business in an
  unrelated field.

Return JSON only:
{{"results": [{{"id": 1, "match": true, "reason": "max 12 words"}}, ...]}}

BUSINESSES:
{items}
"""


def check_matches(company_type: str, location: str, companies: List[Dict]) -> None:
    """Adds 'match' (True / False / None) and 'match_reason' to each company, in place."""
    for c in companies:
        c['match'], c['match_reason'] = None, ''
    if not llm_client.available() or not companies:
        return

    lines = []
    for i, c in enumerate(companies, start=1):
        parts = [f"{i}. {c.get('name', '')} ({c.get('website', '')})"]
        if c.get('category'):
            parts.append(f"Google Maps category: {c['category']}")
        if c.get('page_title'):
            parts.append(f"Website title: {c['page_title'][:150]}")
        if c.get('description'):
            parts.append(f"Description: {c['description'][:300]}")
        if c.get('menu_services'):
            parts.append("Services menu: " + "; ".join(c['menu_services'][:15]))
        if c.get('services'):
            parts.append("Services seen: " + "; ".join(c['services'][:6]))
        lines.append(" | ".join(parts))

    # The user is waiting: if Gemini takes longer than 15 s, show the companies unchecked
    answer = llm_client.ask_ai(PROMPT.format(company_type=company_type, location=location,
                                             items="\n".join(lines)), max_output_tokens=2048,
                               timeout=15, quick=True)
    results = answer.get('results', []) if isinstance(answer, dict) else answer if isinstance(answer, list) else []
    for r in results:
        try:
            c = companies[int(r.get('id')) - 1]
        except (TypeError, ValueError, IndexError, AttributeError):
            continue
        if isinstance(r.get('match'), bool):
            c['match'] = r['match']
            c['match_reason'] = str(r.get('reason') or '')[:120]
