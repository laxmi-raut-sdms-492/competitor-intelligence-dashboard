"""
Saved companies (PostgreSQL): every company analysed on the Companies tab is kept,
so the list is still there the next time the app is opened.

One table, "analyzed_companies": one row per website. Analysing the same website
again updates its row. The full company profile is stored as JSON.

Connection settings come from backend/.env (DB_HOST, DB_PORT, DB_NAME, DB_USER,
DB_PASSWORD). If the database can't be reached, analysing still works; the
companies just aren't saved.
"""

import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

from dotenv import load_dotenv
from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

load_dotenv(Path(__file__).resolve().parent / ".env")
logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


class AnalyzedCompany(Base):
    __tablename__ = "analyzed_companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    site_key: Mapped[str] = mapped_column(String(300), unique=True, index=True)  # e.g. "awrange.com"
    name: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(Text)
    data: Mapped[Dict] = mapped_column(JSONB)                                    # full profile
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class NameGroup(Base):
    """Dashboard: which group a service / technology / industry name belongs to (decided once)."""
    __tablename__ = "name_groups"
    __table_args__ = (UniqueConstraint("kind", "name_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))            # services / technologies / industries
    name_key: Mapped[str] = mapped_column(String(300))       # lower-cased name
    group_name: Mapped[str] = mapped_column(String(100))
    by_ai: Mapped[bool] = mapped_column(default=True)


_engine = None


def _get_engine():
    """Connect once and create the table if needed. Returns None if the database is unavailable."""
    global _engine
    if _engine is None:
        url = URL.create(
            "postgresql+psycopg2",
            username=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "5432")),
            database=os.getenv("DB_NAME"),
        )
        engine = create_engine(url, pool_pre_ping=True)
        Base.metadata.create_all(engine)
        _engine = engine
    return _engine


def site_key(url: str) -> str:
    """Same website = same key: "https://www.Awrange.com/about/" -> "awrange.com"."""
    parsed = urlparse(url if "://" in url else f"https://{url}")
    host = (parsed.hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _summary(row: AnalyzedCompany, industry_groups: Optional[Dict[str, str]] = None) -> Dict:
    d = row.data or {}
    industries = []
    for name in _names(d.get("industry")):
        group = (industry_groups or {}).get(" ".join(name.lower().split()), name)
        if group not in industries:
            industries.append(group)
    size = d.get("company_size") or {}
    return {
        "id": row.id,
        "name": row.name,
        "url": row.url,
        "headquarters": d.get("headquarters") if isinstance(d.get("headquarters"), str) else "",
        "city": _city(d.get("headquarters")),
        "industries": industries,          # merged names when the Dashboard has grouped them
        "size": size.get("category") if isinstance(size, dict) else "",
        "employees": size.get("employee_range") or size.get("employees") if isinstance(size, dict) else None,
        "founded_year": d.get("founded_year") or "Unknown",
        "services_count": len(d.get("services") or []),
        "about": (d.get("about") or "")[:200],
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def save_companies(companies: List[Dict]) -> int:
    """Insert or update each analysed company. Returns how many were saved (0 if the DB is down)."""
    try:
        engine = _get_engine()
        saved = 0
        with Session(engine) as session:
            for c in companies:
                if not c.get("url"):
                    continue
                key = site_key(c["url"])
                row = session.scalar(select(AnalyzedCompany).where(AnalyzedCompany.site_key == key))
                if row is None:
                    row = AnalyzedCompany(site_key=key)
                    session.add(row)
                row.name = c.get("company") or key
                row.url = c["url"]
                row.data = c
                row.updated_at = datetime.now()
                saved += 1
            session.commit()
        return saved
    except Exception as e:
        logger.warning(f"Could not save companies to the database: {e}")
        return 0


def get_recent(urls: List[str], max_age_days: int = 7) -> Dict[str, Dict]:
    """Saved data for websites analysed in the last max_age_days, keyed by site_key.
    Lets Analyze/Compare skip re-reading a website. Empty if the database is down."""
    keys = {site_key(u) for u in urls if u}
    if not keys:
        return {}
    try:
        engine = _get_engine()
        since = datetime.now() - timedelta(days=max_age_days)
        with Session(engine) as session:
            rows = session.scalars(select(AnalyzedCompany).where(
                AnalyzedCompany.site_key.in_(keys), AnalyzedCompany.updated_at >= since)).all()
            return {r.site_key: r.data for r in rows if r.data}
    except Exception as e:
        logger.warning(f"Could not read saved companies: {e}")
        return {}


def list_companies() -> List[Dict]:
    engine = _get_engine()
    with Session(engine) as session:
        rows = session.scalars(select(AnalyzedCompany).order_by(AnalyzedCompany.updated_at.desc())).all()
        groups = {g.name_key: g.group_name for g in
                  session.scalars(select(NameGroup).where(NameGroup.kind == "industries")).all()}
        return [_summary(r, groups) for r in rows]


def get_company(company_id: int) -> Optional[Dict]:
    engine = _get_engine()
    with Session(engine) as session:
        row = session.get(AnalyzedCompany, company_id)
        if row is None:
            return None
        return {**_summary(row), "data": row.data}


def delete_company(company_id: int) -> bool:
    engine = _get_engine()
    with Session(engine) as session:
        row = session.get(AnalyzedCompany, company_id)
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


# ---- Dashboard ----

def _names(value) -> List[str]:
    out = []
    for v in value or []:
        name = v if isinstance(v, str) else (v.get("name") if isinstance(v, dict) else None)
        if name and str(name).strip():
            out.append(str(name).strip()[:200])
    return out


def _city(headquarters) -> str:
    if not isinstance(headquarters, str) or not headquarters.strip():
        return ""
    return headquarters.split(",")[0].strip().rstrip(".").title()


def dashboard_data() -> Dict:
    """Every saved company with its services / technologies / industries mapped to groups
    (same-meaning names merged by AI, decided once and saved). The page counts and filters."""
    from agents import ai_grouping

    engine = _get_engine()
    with Session(engine) as session:
        rows = session.scalars(select(AnalyzedCompany).order_by(AnalyzedCompany.name)).all()
        companies = []
        for r in rows:
            d = r.data or {}
            size = d.get("company_size") or {}
            companies.append({
                "id": r.id,
                "name": r.name,
                "city": _city(d.get("headquarters")),
                "size": (size.get("category") if isinstance(size, dict) else None) or "Unknown",
                "services": _names(d.get("services")),
                "technologies": _names(d.get("tech_stack")),
                "industries": _names(d.get("industry")),
            })

        # Groups already decided
        known = {kind: {} for kind in ai_grouping.KINDS}
        for g in session.scalars(select(NameGroup)).all():
            if g.kind in known:
                known[g.kind][g.name_key] = g.group_name

        # New names -> AI (in batches), else simple cleanup (not saved, so the AI can retry later)
        new = {kind: list(dict.fromkeys(
            n for c in companies for n in c[kind] if ai_grouping.norm(n) not in known[kind]))
            for kind in ai_grouping.KINDS}
        ai_used = False
        if any(new.values()):
            existing = {kind: sorted(set(known[kind].values()))[:300] for kind in ai_grouping.KINDS}
            batch_size = 120
            flat = [(kind, n) for kind in ai_grouping.KINDS for n in new[kind]]
            for start in range(0, len(flat), batch_size):
                chunk = {kind: [] for kind in ai_grouping.KINDS}
                for kind, n in flat[start:start + batch_size]:
                    chunk[kind].append(n)
                groups = ai_grouping.ask_ai_for_groups(chunk, existing)
                for kind, mapping in groups.items():
                    for raw, group in mapping.items():
                        key = ai_grouping.norm(raw)
                        if key not in known[kind]:
                            session.add(NameGroup(kind=kind, name_key=key[:300], group_name=group, by_ai=True))
                            known[kind][key] = group
                            existing[kind].append(group)
                            ai_used = True
            session.commit()

        missing = 0
        for c in companies:
            for kind in ai_grouping.KINDS:
                groups = []
                for n in c[kind]:
                    group = known[kind].get(ai_grouping.norm(n))
                    if group is None:
                        group = ai_grouping.simple_group(n)
                        missing += 1
                    if group not in groups:
                        groups.append(group)
                c[kind] = groups

    return {"companies": companies, "grouped_by_ai": missing == 0, "ai_used_now": ai_used}
