"""
AI strategy for the Compare page (one AI request per comparison, after the
service/technology matching is done):

  - Overlap check: how much each competitor really competes with you, and why.
  - Fill:   competitor gaps worth adding, with 2-3 next steps each.
  - Defend: your own strengths to push, with 2-3 next steps each.
  - Ignore: competitor offerings that don't fit your business, and why.

Every service/technology name the AI mentions is checked against the lists found
on the websites, so it can't make them up. Returns None when no AI is available;
the Compare page then says the strategy isn't available.
"""

import json
import re
from typing import Dict, List, Optional

from . import llm_client

PROMPT = """You are a business strategist. A company ("YOU") is being compared with its
competitors. Using ONLY the data below, write a practical strategy for YOU.

Return JSON only:
{{
  "verdict": "ONE short sentence (max 30 words): how close these competitors are and the main thing YOU should do",
  "overlap": [
    {{"competitor": "competitor name", "level": "High" | "Medium" | "Low",
      "score": 0-100, "summary": "1-2 sentences: how much they really compete with YOU and why"}}
  ],
  "fill": [
    {{"title": "short title", "why": "1-2 sentences: why this gap is worth filling for YOU",
      "items": ["names from MISSING services/technologies this is about"],
      "steps": ["2-3 concrete next steps"]}}
  ],
  "defend": [
    {{"title": "short title", "why": "1-2 sentences: why this is YOUR strength against these competitors",
      "items": ["names from YOUR services/technologies"],
      "steps": ["2-3 concrete next steps"]}}
  ],
  "ignore": [
    {{"title": "short title", "why": "1 sentence: why this doesn't fit YOUR business",
      "items": ["names from MISSING services/technologies"]}}
  ]
}}

Rules:
- One "overlap" entry per competitor. Judge by what each company actually sells and to whom,
  not by shared buzzwords. Score 70-100 = High, 40-69 = Medium, 0-39 = Low.
- "fill": 2-4 gaps that fit what YOU already do (your skills, clients, industry).
- "defend": 2-3 of YOUR strengths that competitors don't match.
- "ignore": group the remaining MISSING items that are far from YOUR business (2-4 groups).
- Every MISSING item should appear in either "fill" or "ignore".
- Steps must be specific actions (e.g. "Add a service page for X", "Build a demo of Y for Z clients").
- Don't invent facts, numbers or clients.
- In the text you write, speak to the company as "you" / "your" in normal lowercase (never "YOU").

DATA:
{data}
"""


def _norm(name: str) -> str:
    return " ".join(str(name).lower().split())


def _say(value, limit: int) -> str:
    """AI-written text: turn any leftover "YOU"/"YOUR" from the prompt into normal "you"/"your"."""
    text = re.sub(r"\b(YOU|YOUR|YOURS)\b", lambda m: m.group(1).lower(), _text(value, limit))
    return text[:1].upper() + text[1:]


def _text(value, limit: int) -> str:
    return str(value or "").strip()[:limit]


def build(target: Dict, competitors: List[Dict], comparison: Dict) -> Optional[Dict]:
    if not llm_client.available() or not competitors:
        return None

    svc = comparison.get("service_comparison", {})
    tech = comparison.get("technology_comparison", {})
    my_items = list(svc.get("common_services", [])) + list(svc.get("unique_to_target", [])) + \
        list(tech.get("common_technologies", [])) + list(tech.get("unique_to_target", []))
    missing_items = list(svc.get("missing_from_target", [])) + list(tech.get("missing_from_target", []))

    data = json.dumps({
        "YOU": {
            "name": target.get("company") or "You",
            "about": _text(target.get("about"), 600),
            "industry": target.get("industry") or [],
            "services_shared_with_competitors": svc.get("common_services", []),
            "services_only_you_offer": svc.get("unique_to_target", []),
            "technologies": list(tech.get("common_technologies", [])) + list(tech.get("unique_to_target", [])),
        },
        "COMPETITORS": [{
            "name": c.get("company") or "Competitor",
            "about": _text(c.get("about"), 600),
            "industry": c.get("industry") or [],
            "services": (c.get("services") or [])[:40],
            "technologies": (c.get("tech_stack") or [])[:25],
        } for c in competitors[:8]],
        "MISSING (competitors have, YOU don't)": {
            "services": svc.get("missing_from_target", []),
            "technologies": tech.get("missing_from_target", []),
        },
    }, ensure_ascii=False)

    answer = llm_client.ask_ai(PROMPT.format(data=data), max_output_tokens=4000, timeout=40)
    if not isinstance(answer, dict):
        return None

    mine = {_norm(n): n for n in my_items}
    missing = {_norm(n): n for n in missing_items}
    rival_names = {_norm(c.get("company") or "Competitor"): c.get("company") or "Competitor"
                   for c in competitors[:8]}

    def pick(names, allowed):
        out = []
        for n in names if isinstance(names, list) else []:
            real = allowed.get(_norm(n))
            if real and real not in out:
                out.append(real)
        return out

    def steps(value):
        return [_say(s, 200) for s in (value if isinstance(value, list) else []) if str(s).strip()][:3]

    overlap = []
    for o in answer.get("overlap") or []:
        if not isinstance(o, dict):
            continue
        name = rival_names.get(_norm(o.get("competitor", "")))
        if not name or name in [x["competitor"] for x in overlap]:
            continue
        try:
            score = max(0, min(100, int(o.get("score", 0))))
        except (TypeError, ValueError):
            score = 0
        level = "High" if score >= 70 else "Medium" if score >= 40 else "Low"
        overlap.append({"competitor": name, "level": level, "score": score,
                        "summary": _say(o.get("summary"), 400)})

    def groups(key, allowed, with_steps):
        out = []
        for g in answer.get(key) or []:
            if isinstance(g, dict) and g.get("title"):
                row = {"title": _say(g["title"], 80), "why": _say(g.get("why"), 400),
                       "items": pick(g.get("items"), allowed)}
                if with_steps:
                    row["steps"] = steps(g.get("steps"))
                out.append(row)
        return out

    result = {
        "verdict": _say(answer.get("verdict"), 300),
        "overlap": overlap,
        "fill": groups("fill", missing, True),
        "defend": groups("defend", mine, True),
        "ignore": groups("ignore", missing, False),
    }
    if not any(result.values()):
        return None
    return result
