"""
AI-written Dashboard insights from the real analysis data: executive summary, market
opportunities, risks, SWOT, strategic recommendations, roadmap and key insights.

One AI request per Dashboard view (Gemini Flash Lite; Gemma as backup). Answers are
remembered for the same data, so reopening the Dashboard doesn't use another request.
Without an AI key (or if the AI fails) the Dashboard keeps its built-in text.
"""

import hashlib
import json
from typing import Dict, List, Optional

from . import llm_client

PROMPT = """You are a business strategy analyst. A user analysed these competitor companies
in their market. Using ONLY the data below, write practical insights for a company that
competes with them. Refer to real names, services, technologies and numbers from the data.
Do not invent facts, figures or percentages that are not in the data.

Return JSON only, in exactly this shape (priority/impact/severity/effort: "High", "Medium" or "Low"):
{{
  "executive_summary": "3-4 sentences on what this market looks like",
  "market_opportunities": [{{"title": "", "description": "", "impact": "", "priority": "", "reasoning": "which data shows this"}}],
  "risks": [{{"title": "", "description": "", "severity": "", "impact": "", "recommendation": ""}}],
  "swot": {{"strengths": [""], "weaknesses": [""], "opportunities": [""], "threats": [""]}},
  "recommendations": [{{"title": "", "description": "", "reason": "", "impact": "", "priority": "", "effort": ""}}],
  "roadmap": {{"30-Day Plan": [""], "90-Day Plan": [""], "6-Month Plan": [""]}},
  "key_insights": [{{"title": "", "description": "", "category": "Market Analysis|Opportunity|Trend|Strategy", "priority": "", "action": ""}}]
}}
Give 3 market_opportunities, 3 risks, 3-4 items per SWOT list, 4 recommendations,
3-4 roadmap steps per phase and 4 key_insights. Keep each text short (1-2 sentences).
SWOT is from the point of view of a company entering/competing in this market.

COMPETITOR DATA:
{data}
"""

_cache: Dict[str, Dict] = {}


def _summary(analysis: Dict, companies: List[Dict]) -> str:
    """Compact version of the analysis (keeps the request small)."""
    rows = []
    for c in companies[:12]:
        size = (c.get('company_size') or {})
        rows.append({
            "name": c.get('company'),
            "type": c.get('business_type') or None,
            "founded": c.get('founded_year'),
            "size": size.get('category'),
            "employees": size.get('employee_range'),
            "headquarters": c.get('headquarters') if isinstance(c.get('headquarters'), str) else None,
            "services": (c.get('services') or [])[:12],
            "products": (c.get('products') or [])[:6],
            "technologies": (c.get('tech_stack') or [])[:10],
            "industries": (c.get('industry') or [])[:8],
            "clients": ((c.get('clients') or {}).get('names') or [])[:6],
        })
    overview = {
        "companies_analysed": len(companies),
        "most_common_services": [s.get('name') for s in (analysis or {}).get('service_analysis', {}).get('top_services', [])[:10]],
        "most_common_technologies": [t.get('name') for t in (analysis or {}).get('technology_analysis', {}).get('top_technologies', [])[:10]],
    }
    return json.dumps({"overview": overview, "companies": rows}, ensure_ascii=False)


def generate_insights(analysis: Dict, companies: List[Dict]) -> Optional[Dict]:
    if not llm_client.available() or not companies:
        return None
    data = _summary(analysis, companies)
    key = hashlib.sha256(data.encode()).hexdigest()
    if key in _cache:
        return _cache[key]
    answer = llm_client.ask_ai(PROMPT.format(data=data), max_output_tokens=4000)
    if not isinstance(answer, dict) or not answer.get('swot'):
        return None
    _cache[key] = answer
    return answer
