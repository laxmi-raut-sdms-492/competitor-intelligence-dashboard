"""
Saved companies (PostgreSQL): every company analysed on the Companies tab is kept,
so the list is still there the next time the app is opened.

One table, "analyzed_companies": one row per website. Analysing the same website
again updates its row. The full company profile is stored as JSON.

Connection settings come from backend/.env (DB_HOST, DB_PORT, DB_NAME, DB_USER,
DB_PASSWORD). If the database can't be reached, analysing still works; the
companies just aren't saved.
"""

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

from dotenv import load_dotenv
from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, create_engine, delete, select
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


class TechType(Base):
    """Dashboard: the type of a technology group (Tech area, Language & framework, ...), decided once by AI."""
    __tablename__ = "tech_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name_key: Mapped[str] = mapped_column(String(300), unique=True)   # lower-cased group name
    tech_type: Mapped[str] = mapped_column(String(40))


class CompanySnapshot(Base):
    """Dashboard trend line: the technologies a company used on one day. A row is added
    each time the company is analysed (one per company per day), so changes can be seen."""
    __tablename__ = "company_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    site_key: Mapped[str] = mapped_column(String(300), index=True)
    taken_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    technologies: Mapped[List] = mapped_column(JSONB)


class SavedComparison(Base):
    """Compare page: the last result for one set of companies, so running the same
    comparison again is instant (until one of the companies is analysed again)."""
    __tablename__ = "saved_comparisons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(Text, unique=True, index=True)   # "you.com|rival1.com,rival2.com"
    result: Mapped[Dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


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
                _snapshot(session, key, _names(c.get("tech_stack")), row.updated_at)
                saved += 1
            session.commit()
        return saved
    except Exception as e:
        logger.warning(f"Could not save companies to the database: {e}")
        return 0


def _snapshot(session: Session, key: str, technologies: List[str], when: datetime) -> None:
    """Keep one snapshot per company per day: the day's latest analysis replaces an earlier one."""
    day_start = datetime(when.year, when.month, when.day)
    snap = session.scalar(select(CompanySnapshot).where(
        CompanySnapshot.site_key == key, CompanySnapshot.taken_at >= day_start))
    if snap is None:
        session.add(CompanySnapshot(site_key=key, taken_at=when, technologies=technologies))
    else:
        snap.taken_at, snap.technologies = when, technologies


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
        return {**_summary(row), "data": row.data, "tech_types": _tech_types_for(session, row.data or {})}


def _tech_types_for(session: Session, data: Dict) -> Dict[str, str]:
    """{technology name as saved: type}, using the groups and types the Dashboard saved.
    Names not sorted yet get "Other" (they are sorted the next time the Dashboard opens)."""
    from agents import ai_grouping

    names = _names(data.get("tech_stack"))
    if not names:
        return {}
    groups = {g.name_key: g.group_name for g in session.scalars(
        select(NameGroup).where(NameGroup.kind == "technologies")).all()}
    types = {t.name_key: t.tech_type for t in session.scalars(select(TechType)).all()}
    out = {}
    for n in names:
        group = groups.get(ai_grouping.norm(n), n)
        out[n] = types.get(ai_grouping.norm(group)) or types.get(ai_grouping.norm(n)) or ai_grouping.OTHER_TYPE
    return out


def delete_company(company_id: int) -> bool:
    engine = _get_engine()
    with Session(engine) as session:
        row = session.get(AnalyzedCompany, company_id)
        if row is None:
            return False
        session.execute(delete(CompanySnapshot).where(CompanySnapshot.site_key == row.site_key))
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


_US_STATES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware",
    "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky",
    "louisiana", "maine", "maryland", "massachusetts", "michigan", "minnesota", "mississippi",
    "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey", "new mexico",
    "new york", "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania",
    "rhode island", "south carolina", "south dakota", "tennessee", "texas", "utah", "vermont",
    "virginia", "washington", "west virginia", "wisconsin", "wyoming", "district of columbia",
}
_US_STATE_CODES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS",
    "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY",
    "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV",
    "WI", "WY", "DC",
}
_COUNTRIES = {
    "usa": "USA", "us": "USA", "u.s.": "USA", "u.s.a.": "USA", "united states": "USA",
    "united states of america": "USA", "uk": "UK", "united kingdom": "UK", "england": "UK",
    "canada": "Canada", "australia": "Australia", "germany": "Germany", "france": "France",
    "netherlands": "Netherlands", "ireland": "Ireland", "singapore": "Singapore", "uae": "UAE",
    "united arab emirates": "UAE", "japan": "Japan", "china": "China", "israel": "Israel",
    "sweden": "Sweden", "switzerland": "Switzerland", "spain": "Spain", "italy": "Italy",
}


def _year(value) -> Optional[int]:
    """Founded year as a number, or None when it isn't a real year."""
    try:
        year = int(str(value).strip()[:4])
    except (TypeError, ValueError):
        return None
    return year if 1800 <= year <= datetime.now().year else None


def _city(headquarters) -> str:
    """City for Indian companies; country (e.g. USA) for companies outside India."""
    if not isinstance(headquarters, str) or not headquarters.strip():
        return ""
    parts = [p.strip().rstrip(".").strip() for p in headquarters.split(",") if p.strip()]
    if not parts:
        return ""
    for part in parts[1:]:
        key = part.lower()
        if key in _COUNTRIES:
            return _COUNTRIES[key]
        if key in _US_STATES or part in _US_STATE_CODES:
            return "USA"
    return parts[0].title()


def dashboard_data() -> Dict:
    """Every saved company with its services / technologies / industries mapped to groups
    (same-meaning names merged by AI, decided once and saved). The page counts and filters."""
    from agents import ai_grouping

    engine = _get_engine()
    with Session(engine) as session:
        rows = session.scalars(select(AnalyzedCompany).order_by(AnalyzedCompany.name)).all()

        # Technology history for the trend chart. Companies saved before history was kept
        # get their first snapshot now, dated when their data was read.
        snaps: Dict[str, List[CompanySnapshot]] = {}
        for snap in session.scalars(select(CompanySnapshot).order_by(CompanySnapshot.taken_at)).all():
            snaps.setdefault(snap.site_key, []).append(snap)
        for r in rows:
            if r.site_key not in snaps:
                snap = CompanySnapshot(site_key=r.site_key, taken_at=r.updated_at or datetime.now(),
                                       technologies=_names((r.data or {}).get("tech_stack")))
                session.add(snap)
                snaps[r.site_key] = [snap]
        session.commit()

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
                "founded_year": _year(d.get("founded_year")),
                "history": [{"date": s.taken_at.date().isoformat(), "technologies": list(s.technologies or [])}
                            for s in snaps.get(r.site_key, [])],
            })

        # Groups already decided
        known = {kind: {} for kind in ai_grouping.KINDS}
        for g in session.scalars(select(NameGroup)).all():
            if g.kind in known:
                known[g.kind][g.name_key] = g.group_name

        # New names -> AI (in batches), else simple cleanup (not saved, so the AI can retry later)
        def all_names(c, kind):
            extra = [n for h in c["history"] for n in h["technologies"]] if kind == "technologies" else []
            return c[kind] + extra

        new = {kind: list(dict.fromkeys(
            n for c in companies for n in all_names(c, kind) if ai_grouping.norm(n) not in known[kind]))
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

        def to_groups(kind, names):
            nonlocal missing
            groups = []
            for n in names:
                group = known[kind].get(ai_grouping.norm(n))
                if group is None:
                    group = ai_grouping.simple_group(n)
                    missing += 1
                if group not in groups:
                    groups.append(group)
            return groups

        for c in companies:
            for kind in ai_grouping.KINDS:
                c[kind] = to_groups(kind, c[kind])
            for h in c["history"]:
                h["technologies"] = to_groups("technologies", h["technologies"])

        # Type of each technology group (for the chart filter). New groups -> AI in batches,
        # else "Other" (not saved, so the AI can try again next time).
        types = {t.name_key: t.tech_type for t in session.scalars(select(TechType)).all()}
        tech_names = list(dict.fromkeys(t for c in companies for t in c["technologies"]))
        untyped = [t for t in tech_names if ai_grouping.norm(t) not in types]
        for start in range(0, len(untyped), 150):
            for name, tech_type in ai_grouping.ask_ai_for_types(untyped[start:start + 150]).items():
                key = ai_grouping.norm(name)[:300]
                if key not in types:
                    session.add(TechType(name_key=key, tech_type=tech_type))
                    types[key] = tech_type
                    ai_used = True
        if untyped:
            session.commit()
        tech_types = {t: types.get(ai_grouping.norm(t), ai_grouping.OTHER_TYPE) for t in tech_names}

    return {"companies": companies, "tech_types": tech_types,
            "grouped_by_ai": missing == 0, "ai_used_now": ai_used}


# ---------- Saved comparisons (Compare page) ----------

def comparison_key(target_url: str, competitor_urls: List[str]) -> str:
    """Same companies = same key, whatever the order of the competitors or the URL spelling."""
    rivals = sorted({site_key(u) for u in competitor_urls if u})
    return f"{site_key(target_url)}|{','.join(rivals)}"


def get_saved_comparison(key: str, max_age_days: int = 7) -> Optional[Dict]:
    """The saved result, or None when there is none, it is older than max_age_days,
    or one of its companies was analysed again after it was made."""
    try:
        engine = _get_engine()
        with Session(engine) as session:
            row = session.scalar(select(SavedComparison).where(SavedComparison.key == key))
            if row is None or row.created_at < datetime.now() - timedelta(days=max_age_days):
                return None
            target, _, rivals = key.partition("|")
            keys = [target] + [k for k in rivals.split(",") if k]
            changed = session.scalar(select(AnalyzedCompany.id).where(
                AnalyzedCompany.site_key.in_(keys), AnalyzedCompany.updated_at > row.created_at).limit(1))
            if changed:
                return None
            return {**row.result, "saved_at": row.created_at.isoformat()}
    except Exception as e:
        logger.warning(f"Could not read saved comparison: {e}")
        return None


def save_comparison(key: str, result: Dict) -> None:
    try:
        engine = _get_engine()
        with Session(engine) as session:
            row = session.scalar(select(SavedComparison).where(SavedComparison.key == key))
            if row is None:
                row = SavedComparison(key=key)
                session.add(row)
            row.result = json.loads(json.dumps(result, default=str))   # dates etc. -> text, like the API sends
            row.created_at = datetime.now()
            session.commit()
    except Exception as e:
        logger.warning(f"Could not save comparison: {e}")
