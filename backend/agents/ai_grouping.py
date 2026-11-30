"""
Groups same-meaning names for the Dashboard charts, e.g.
"SEO", "SEO Services", "Search Engine Optimization" -> "SEO".

Works for services, technologies and industries. Every name is grouped only once:
the answer is saved in the database (table "name_groups"), so an AI request is
made only when new names appear (one request for all of them). If the AI isn't
available, a simple cleanup is used instead and the names are tried again later.
"""

import json
import re
from typing import Dict, List

from . import llm_client

KINDS = ("services", "technologies", "industries")

PROMPT = """Group names that mean the same thing, for charts of a market.
For each name in NEW, give the group it belongs to. Use a short, clear group name
(2-4 words, Title Case, e.g. "SEO", "Web Design", "Social Media Marketing", "React",
"Healthcare"). Names that mean the same thing MUST get exactly the same group name.
If a NEW name matches one of the EXISTING groups, use that exact group name.
Don't merge things that are different (e.g. "Web Design" and "Web Development" stay separate).
Technologies: keep the specific tool/product name (e.g. "WordPress", "React", "AWS", "Shopify");
only merge spelling variants ("ReactJS" = "React", "Amazon Web Services" = "AWS"). Never replace a
tool with a category like "CMS" or "Cloud".

Return JSON only: {{"services": {{"name": "group"}}, "technologies": {{...}}, "industries": {{...}}}}

EXISTING groups: {existing}
NEW names: {new}
"""

_FILLER = re.compile(
    r"\b(services?|solutions?|company|agency|consulting|in [a-z]+|pune|india|mumbai|bangalore|delhi)\b", re.I
)


def norm(name: str) -> str:
    return " ".join(str(name).lower().split())


def simple_group(name: str) -> str:
    """Fallback without AI: drop filler words like "services" / "agency" / city names."""
    text = _FILLER.sub(" ", str(name))
    text = re.sub(r"[^\w&+.#/ -]", " ", text)
    text = " ".join(text.split()).strip(" -&/")
    if not text:
        text = str(name).strip()
    return text if any(c.isupper() for c in text[1:]) else text.title()


def ask_ai_for_groups(new: Dict[str, List[str]], existing: Dict[str, List[str]]) -> Dict[str, Dict[str, str]]:
    """One AI request for all new names. Returns {kind: {raw name: group}} (may be partial or empty)."""
    if not llm_client.available() or not any(new.values()):
        return {}
    answer = llm_client.ask_ai(
        PROMPT.format(existing=json.dumps(existing, ensure_ascii=False),
                      new=json.dumps(new, ensure_ascii=False)),
        max_output_tokens=6000, timeout=60,
    )
    if not isinstance(answer, dict):
        return {}
    out = {}
    for kind in KINDS:
        wanted = {norm(n): n for n in new.get(kind, [])}
        got = answer.get(kind) if isinstance(answer.get(kind), dict) else {}
        out[kind] = {}
        for raw, group in got.items():
            original = wanted.get(norm(raw))
            if original and isinstance(group, str) and group.strip():
                out[kind][original] = group.strip()[:80]
    return out
