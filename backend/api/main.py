from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict
from datetime import datetime
import sys
import asyncio
import json
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.enhanced_scraper import EnhancedScraperAgent
from agents.cleaner_agent import CleanerAgent
from agents.analyzer_agent import AnalyzerAgent
from agents.base_agent import AgentOrchestrator
from company_search import company_search
from company_discovery_v2 import company_discovery
import company_store
import locations

app = FastAPI(title="Competitor Intelligence Dashboard")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize agents
orchestrator = AgentOrchestrator()
orchestrator.register(EnhancedScraperAgent())
orchestrator.register(CleanerAgent())
orchestrator.register(AnalyzerAgent())

reports = {}

class AnalyzeRequest(BaseModel):
    urls: List[str]
    force: bool = False     # True = read the website again even if saved recently (Re-analyze)

class DiscoverRequest(BaseModel):
    location: str
    company_type: str

@app.get("/")
def root():
    return {
        "message": "Competitor Intelligence API",
        "status": "running",
        "agents": ["EnhancedScraperAgent", "CleanerAgent", "AnalyzerAgent"]
    }

@app.get("/health")
def health():
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}

@app.post("/api/analyze")
async def analyze(request: AnalyzeRequest):
    try:
        # Websites analysed in the last 7 days are taken from the database (instant);
        # only the rest are read. All of those are read at the same time.
        recent = {} if request.force else company_store.get_recent(request.urls)
        reused = [u for u in request.urls if company_store.site_key(u) in recent]
        to_read = [u for u in request.urls if u not in reused]

        results = {}
        if to_read:
            workflow = [
                {"name": "scrape", "agent": "EnhancedScraperAgent", "input": {"urls": to_read}},
                {"name": "clean", "agent": "CleanerAgent", "depends_on": "EnhancedScraperAgent"},
                {"name": "analyze", "agent": "AnalyzerAgent", "depends_on": "CleanerAgent"}
            ]
            results = await orchestrator.execute(workflow)

        # Keep every analysed company in the database (Companies tab list)
        cleaned = results.get("CleanerAgent", {}).get("cleaned_data", []) or []
        saved = company_store.save_companies(cleaned)

        # Reused companies appear in the results like freshly read ones
        scraper = results.setdefault("EnhancedScraperAgent", {})
        scraper.setdefault("scraped_data", []).extend(
            {"url": u, "status": "success", "from_saved": True} for u in reused)
        results.setdefault("CleanerAgent", {}).setdefault("cleaned_data", []).extend(
            recent[company_store.site_key(u)] for u in reused)

        report_id = f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        reports[report_id] = {
            "report_id": report_id,
            "generated_at": datetime.now().isoformat(),
            "urls": request.urls,
            "status": "completed",
            **results
        }

        return {
            "status": "success",
            "report_id": report_id,
            "saved": saved,
            # Re-reads the site cut short: the earlier, fuller data was kept
            "kept_previous": [c.get("url") for c in cleaned if c.get("kept_previous")],
            "reused": len(reused),
            "results": results
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Saved companies (Companies tab) ----

@app.get("/api/companies")
def list_saved_companies():
    try:
        return {"companies": company_store.list_companies()}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database not available: {e}")


@app.get("/api/companies/{company_id}")
def get_saved_company(company_id: int):
    try:
        company = company_store.get_company(company_id)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database not available: {e}")
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


@app.get("/api/dashboard")
def dashboard():
    """Saved companies for the Dashboard charts (names grouped by meaning)."""
    try:
        return company_store.dashboard_data()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database not available: {e}")


@app.delete("/api/companies/{company_id}")
def delete_saved_company(company_id: int):
    try:
        deleted = company_store.delete_company(company_id)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database not available: {e}")
    if not deleted:
        raise HTTPException(status_code=404, detail="Company not found")
    return {"status": "deleted"}


@app.post("/api/insights")
def ai_insights(request: dict):
    """AI-written Dashboard insights (SWOT, recommendations, roadmap...) from an analysis.
    Returns {"insights": null} when no AI is available; the Dashboard then shows its built-in text."""
    from agents.ai_insights import generate_insights
    insights = generate_insights(request.get("analysis") or {}, request.get("companies") or [])
    return {"insights": insights}

@app.get("/api/reports")
def get_reports():
    return {"reports": list(reports.values())}

@app.get("/api/alerts")
def get_alerts():
    return {"alerts": []}

@app.get("/api/sentiment/{company}")
def get_sentiment(company: str):
    return {"sentiment": {
        "company": company,
        "average_polarity": 0,
        "positive_count": 0,
        "negative_count": 0,
        "neutral_count": 0,
        "overall": "neutral",
        "sentiments": []
    }}

@app.get("/api/search/companies")
def search_companies(q: str):
    if not q:
        return {"error": "Please provide a search query"}
    companies = company_search.search_with_llm(q)
    return {
        "query": q,
        "count": len(companies),
        "companies": companies
    }

@app.get("/api/locations")
def location_suggestions(q: str = ""):
    """Live place suggestions for the Location box (Photon). Empty list if the service is down."""
    try:
        return {"suggestions": locations.suggest(q)}
    except Exception as e:
        print(f"Location suggestions failed: {e}")
        return {"suggestions": []}

@app.post("/api/discover-companies-v2")
def discover_companies_v2(request: DiscoverRequest):
    """Company discovery - synchronous version"""
    if not request.location or not request.company_type:
        return {"error": "Location and company type are required"}
    
    result = company_discovery.discover(request.location, request.company_type)
    return _discovery_response(result, request.location, request.company_type)


class MoreRequest(BaseModel):
    search_id: str


@app.post("/api/discover-companies-v2/more")
def discover_more(request: MoreRequest):
    """Next batch of companies for an earlier search ("Load more"). No new Google searches."""
    result = company_discovery.load_more(request.search_id)
    return _discovery_response(result, None, None)


def _discovery_response(result: Dict, location, company_type) -> Dict:
    companies = result.get("companies", [])
    return {
        "location": location,
        "company_type": company_type,
        "count": len(companies),
        "companies": companies,
        "search_id": result.get("search_id"),
        "has_more": result.get("has_more", False),
        "total_candidates": result.get("total_candidates", 0),
        "search_engine": result.get("search_engine"),
        "removed_count": result.get("removed_count", 0),
        "warnings": result.get("warnings", []),
        "error": result.get("error"),
    }

@app.get("/api/agents/status")
def agent_status():
    return {"agents": {
        name: {"status": agent.status, "memory": len(agent.memory)}
        for name, agent in orchestrator.agents.items()
    }}

@app.delete("/api/reports/{report_id}")
def delete_report(report_id: str):
    if report_id in reports:
        del reports[report_id]
        return {"status": "deleted"}
    raise HTTPException(404, "Report not found")

from agents.comparison_agent import ComparisonAgent
import traceback

async def _no_step(step: str, text: str, **extra) -> None:
    pass


def _site_name(url: str) -> str:
    from urllib.parse import urlparse
    return urlparse(url if '://' in url else 'https://' + url).netloc.removeprefix('www.') or url


async def _run_with_progress(job, urls: List[str], on_step) -> Dict:
    """Run the reading workflow; meanwhile send each website's page progress twice a second
    (see site_crawler.report_progress), so the loading screen can show "8 of ~17 pages"."""
    from agents.site_crawler import get_progress, clear_progress
    for u in urls:
        clear_progress(u)
    task = asyncio.create_task(job)
    label = f"Reading {len(urls)} website{'s' if len(urls) != 1 else ''}"
    last = None
    while not task.done():
        sites = []
        for u in urls:
            p = get_progress(u) or {"read": 0, "expected": 0, "stage": "reading"}
            sites.append({"site": _site_name(u), **p})
        if sites != last:
            await on_step("reading", label, sites=sites)
            last = sites
        await asyncio.wait({task}, timeout=0.5)
    for u in urls:
        clear_progress(u)
    return task.result()


async def _compare(request: dict, on_step=_no_step) -> Dict:
    """Compare your company with competitors. on_step(step, text) reports progress:
    "reading" -> "comparing" -> "strategy". A saved result for the same companies is
    returned straight away (unless request["force"]); see company_store.get_saved_comparison."""
    target_url = request.get("target_url", "").strip()
    competitor_urls = [u.strip() for u in request.get("competitor_urls", []) if u and u.strip()]

    if not target_url:
        return {"error": "Target URL is required"}
    if not competitor_urls:
        return {"error": "At least one competitor URL is required"}

    key = company_store.comparison_key(target_url, competitor_urls)
    if not request.get("force"):
        saved = company_store.get_saved_comparison(key)
        if saved:
            await on_step("saved", "Found a saved result for these companies")
            return company_store.apply_gap_feedback({**saved, "from_saved": True},
                                                    company_store.get_gap_feedback(target_url))

    # Websites analysed in the last 7 days come from the database; all others
    # (your company and the competitors) are read together, at the same time.
    all_urls = [target_url] + competitor_urls
    recent = company_store.get_recent(all_urls)
    to_read = [u for u in all_urls if company_store.site_key(u) not in recent]
    fresh = {}
    if to_read:
        await on_step("reading", f"Reading {len(to_read)} website{'s' if len(to_read) != 1 else ''}")
        workflow = [
            {"name": "scrape", "agent": "EnhancedScraperAgent", "input": {"urls": to_read}},
            {"name": "clean", "agent": "CleanerAgent", "depends_on": "EnhancedScraperAgent"}
        ]
        results = await _run_with_progress(orchestrator.execute(workflow), to_read, on_step)
        for c in results.get('CleanerAgent', {}).get('cleaned_data', []) or []:
            fresh[c.get("url")] = c
    else:
        await on_step("reading", "All companies were analysed recently: using saved data")

    def data_for(url):
        return fresh.get(url) or recent.get(company_store.site_key(url))

    target_company = data_for(target_url)
    if not target_company:
        return {"error": f"Failed to scrape target: {target_url}"}

    competitor_data = [d for d in (data_for(u) for u in competitor_urls) if d]
    if not competitor_data:
        return {"error": "Failed to scrape competitors"}

    try:
        comparison_result = await ComparisonAgent().process({
            "target": target_company,
            "competitors": competitor_data,
            "on_step": on_step,
        })
    except Exception as e:
        print(f"Comparison agent error: {str(e)}")
        print(traceback.format_exc())
        return {
            "error": "Comparison failed",
            "detail": str(e),
            "target": target_company,
            "competitors": competitor_data
        }

    result = {
        "status": "success",
        "target": target_company,
        "competitors": competitor_data,
        "comparison": comparison_result.get("comparison", {}),
        "generated_at": datetime.now().isoformat()
    }
    # Only save full AI results, so a run where the AI was busy is tried again next time
    if result["comparison"].get("ai") and result["comparison"].get("strategy"):
        company_store.save_comparison(key, result)
    # Your "we already do this" / "not interested" choices (saved copy stays as the AI made it)
    return company_store.apply_gap_feedback(result, company_store.get_gap_feedback(target_url))


# ---- Feedback on Fill suggestions (Compare page) ----

class GapFeedbackRequest(BaseModel):
    target_url: str
    item: str
    choice: Optional[str] = None     # "have" / "skip"; leave out to remove (undo)


@app.post("/api/gap-feedback")
def save_gap_feedback(request: GapFeedbackRequest):
    """Remember (or, without choice, forget) what you said about one Fill item."""
    ok = (company_store.set_gap_feedback(request.target_url, request.item, request.choice) if request.choice
          else company_store.remove_gap_feedback(request.target_url, request.item))
    if not ok:
        raise HTTPException(500, "Could not save your choice (database unavailable?)")
    return {"status": "ok", "gap_feedback": company_store.get_gap_feedback(request.target_url)}


@app.post("/api/compare")
async def compare_companies(request: dict):
    """Compare target company with competitors (one answer at the end)."""
    try:
        return await _compare(request)
    except Exception as e:
        print(f"API error: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/compare/stream")
async def compare_companies_stream(request: dict):
    """Same as /api/compare, but sends one JSON line per step while it works,
    then {"done": <result>} at the end. The Compare page uses it to show progress."""
    queue: asyncio.Queue = asyncio.Queue()

    async def on_step(step: str, text: str, **extra) -> None:
        await queue.put({"step": step, "text": text, **extra})

    async def run():
        try:
            await queue.put({"done": await _compare(request, on_step)})
        except Exception as e:
            print(traceback.format_exc())
            await queue.put({"done": {"error": "Comparison failed", "detail": str(e)}})

    async def events():
        task = asyncio.create_task(run())
        while True:
            event = await queue.get()
            yield json.dumps(event, default=str) + "\n"
            if "done" in event:
                break
        await task

    return StreamingResponse(events(), media_type="application/x-ndjson")
