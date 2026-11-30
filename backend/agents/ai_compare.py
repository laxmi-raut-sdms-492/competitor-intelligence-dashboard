"""
AI comparison for the Compare page: your company vs competitors.

  - Services and technologies are matched by MEANING, not exact spelling
    ("AI & Data Services" = "Artificial Intelligence and Data"), giving correct
    Shared / Your unique / Missing lists.
  - Missing items are ordered by how many competitors offer them.

One AI request per comparison (Gemini Flash Lite; Gemma as backup). Every name in
the answer is checked against the lists found on the websites, so the AI can't add
services or technologies that weren't found. Returns None when no AI is available;
the Compare page then uses the exact-name comparison.
"""

import json
from typing import Dict, List, Optional

from . import llm_client

PROMPT = """Compare a company ("YOU") with its competitors, using ONLY the lists below.

Match services by MEANING, not exact wording (e.g. "AI & Data Services" and
"Artificial Intelligence and Data" are the same service). Do the same for technologies.
Use the names exactly as they appear in the lists.

Return JSON only:
{{
  "services": {{
    "shared": [{{"you": "name from YOUR services", "competitors": ["matching names from competitor services"]}}],
    "unique_to_you": ["names from YOUR services that no competitor offers"],
    "not_services": ["names from ANY services list that are not real services: menu or button text,
                     headings, slogans, place names, product names"]
  }},
  "technologies": {{
    "shared": [{{"you": "name from YOUR technologies", "competitors": ["competitor technology names it covers"]}}],
    "unique_to_you": ["names from YOUR technologies no competitor uses"]
  }}
}}
In services "shared", list EVERY competitor service name that matches one of YOUR services.
In technologies "shared", list EVERY competitor technology that YOU already cover. A specific
technology covers its broad category: AWS, Azure or GCP cover "Cloud computing"; RAG, LLMs, SLMs
or Agentic AI cover "Generative AI"; TensorFlow covers "Machine learning".
Don't invent anything.

DATA:
{data}
"""


def _norm(name: str) -> str:
    return " ".join(str(name).lower().split())


def compare(target: Dict, competitors: List[Dict]) -> Optional[Dict]:
    if not llm_client.available() or not competitors:
        return None

    you = {"name": target.get("company") or "You",
           "services": (target.get("services") or [])[:40],
           "technologies": (target.get("tech_stack") or [])[:25]}
    rivals = [{"name": c.get("company") or "Competitor",
               "services": (c.get("services") or [])[:60],
               "technologies": (c.get("tech_stack") or [])[:25]} for c in competitors[:8]]
    data = json.dumps({"YOU": you, "COMPETITORS": rivals}, ensure_ascii=False)

    answer = llm_client.ask_ai(PROMPT.format(data=data), max_output_tokens=4000, timeout=40)
    if not isinstance(answer, dict):
        return None

    # Only names that were really found on the websites are kept
    my_services = {_norm(s): s for s in you["services"]}
    my_tech = {_norm(t): t for t in you["technologies"]}

    def pick(names, allowed):
        out = []
        for n in names if isinstance(names, list) else []:
            real = allowed.get(_norm(n))
            if real and real not in out:
                out.append(real)
        return out

    svc = answer.get("services") or {}
    junk = {_norm(n) for n in svc.get("not_services") or [] if isinstance(n, str)}
    shared, matched = [], set()           # matched = competitor service names that YOU also offer
    for item in svc.get("shared") or []:
        if isinstance(item, dict):
            mine = my_services.get(_norm(item.get("you", "")))
            if mine and mine not in shared:
                shared.append(mine)
            for n in item.get("competitors") or []:
                if isinstance(n, str):
                    matched.add(_norm(n))

    # Every service of every competitor, marked "you have it" or not (junk removed).
    # The Missing list is built from this, so no competitor service gets lost.
    breakdown, missing_by = [], {}
    for comp, r in zip(competitors, rivals):
        items = []
        for name in r["services"]:
            key = _norm(name)
            if key in junk or key in [_norm(i["name"]) for i in items]:
                continue
            have = key in matched or key in my_services
            items.append({"name": name, "you_have": have})
            if not have:
                missing_by.setdefault(key, {"name": name, "by": []})
                if r["name"] not in missing_by[key]["by"]:
                    missing_by[key]["by"].append(r["name"])
        breakdown.append({"name": r["name"], "url": comp.get("url", ""), "services": items})
    missing_services = sorted(missing_by.values(), key=lambda m: -len(m["by"]))
    unique_services = [s for s in pick(svc.get("unique_to_you"), my_services) if s not in shared]

    tech = answer.get("technologies") or {}
    shared_tech, tech_matched = [], set()   # tech_matched = competitor technologies YOU already cover
    for item in tech.get("shared") or []:
        if isinstance(item, dict):
            mine = my_tech.get(_norm(item.get("you", "")))
            covers = [n for n in item.get("competitors") or [] if isinstance(n, str)]
            if mine and covers and mine not in shared_tech:
                shared_tech.append(mine)
            tech_matched.update(_norm(n) for n in covers)
        elif isinstance(item, str) and my_tech.get(_norm(item)) and my_tech[_norm(item)] not in shared_tech:
            shared_tech.append(my_tech[_norm(item)])
    unique_tech = [t for t in you["technologies"] if t not in shared_tech]   # all the rest of yours
    # Missing = every competitor technology you don't cover (built here so none get lost)
    tech_missing_by = {}
    for r in rivals:
        for name in r["technologies"]:
            key = _norm(name)
            if key in tech_matched or key in my_tech:
                continue
            row = tech_missing_by.setdefault(key, {"name": name, "by": []})
            if r["name"] not in row["by"]:
                row["by"].append(r["name"])
    missing_tech = sorted(tech_missing_by.values(), key=lambda m: -len(m["by"]))

    if not (shared or unique_services or missing_services):
        return None
    return {
        "services": {"common": shared, "unique": unique_services, "missing": missing_services,
                     "breakdown": breakdown},
        "technologies": {"common": shared_tech, "unique": unique_tech, "missing": missing_tech},
    }
