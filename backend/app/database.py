"""Database models for ConstructBid AI v7."""
import os
from sqlalchemy import create_engine, Column, String, Float, Integer, Boolean, Text, DateTime, JSON
from sqlalchemy.orm import sessionmaker, declarative_base
from datetime import datetime

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://") and "+psycopg" not in DATABASE_URL:
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

engine = create_engine(DATABASE_URL, pool_pre_ping=True) if DATABASE_URL else None
SessionLocal = sessionmaker(bind=engine) if engine else None
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    name = Column(String, default="")
    company_id = Column(String, nullable=False)
    role = Column(String, default="admin")
    created_at = Column(DateTime, default=datetime.utcnow)

class Partner(Base):
    __tablename__ = "partners"
    id = Column(String, primary_key=True)
    company_id = Column(String, nullable=False)
    name = Column(String, default="")
    contact_name = Column(String, default="")
    email = Column(String, default="")
    phone = Column(String, default="")
    naics = Column(JSON, default=list)
    certifications = Column(JSON, default=list)
    location = Column(String, default="")
    services = Column(Text, default="")
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

class Document(Base):
    __tablename__ = "documents"
    id = Column(String, primary_key=True)
    company_id = Column(String, nullable=False)
    name = Column(String, default="")
    category = Column(String, default="other")
    notes = Column(Text, default="")
    file_url = Column(String, default="")
    file_data = Column(Text, default="")
    file_type = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

class ContentSnippet(Base):
    __tablename__ = "content_snippets"
    id = Column(String, primary_key=True)
    company_id = Column(String, nullable=False)
    title = Column(String, default="")
    category = Column(String, default="other")
    content = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

class EntityCache(Base):
    __tablename__ = "entity_cache"
    id = Column(String, primary_key=True)
    cache_key = Column(String, nullable=False, index=True)
    payload = Column(JSON, default=list)
    fetched_at = Column(DateTime, default=datetime.utcnow)

class SavedSearch(Base):
    __tablename__ = "saved_searches"
    id = Column(String, primary_key=True)
    company_id = Column(String, nullable=False)
    name = Column(String, default="")
    filters = Column(JSON, default=dict)
    alert_enabled = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class Company(Base):
    __tablename__ = "companies"
    id = Column(String, primary_key=True)
    name = Column(String, default="New Company")
    services = Column(JSON, default=list)
    certifications = Column(JSON, default=list)
    naics = Column(JSON, default=list)
    bonding_capacity = Column(Float, default=0)
    regions = Column(JSON, default=list)
    sam_api_key = Column(String, default="")
    notify_email = Column(String, default="")
    notify_phone = Column(String, default="")
    notify_enabled = Column(Boolean, default=False)
    notify_min_score = Column(Integer, default=75)
    digest_frequency = Column(String, default="weekly")
    stripe_customer_id = Column(String, default="")
    stripe_subscription_id = Column(String, default="")
    plan_status = Column(String, default="trial")
    trial_ends_at = Column(DateTime, nullable=True)
    theme = Column(String, default="dark-blue")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Opportunity(Base):
    __tablename__ = "opportunities"
    id = Column(String, primary_key=True)
    company_id = Column(String, default="")
    title = Column(String, default="")
    agency = Column(String, default="")
    naics = Column(String, default="")
    location = Column(String, default="")
    due_date = Column(String, default="")
    value = Column(Float, default=0)
    set_aside = Column(String, default="")
    scope = Column(Text, default="")
    status = Column(String, default="new")  # new, pursuing, submitted, won, lost, passed
    source = Column(String, default="manual")
    notes = Column(Text, default="")
    outcome = Column(String, default="")  # won, lost, no-bid, pending
    outcome_value = Column(Float, default=0)  # actual award value
    sam_notice_id = Column(String, nullable=True)
    sam_sol_number = Column(String, default="")
    sam_posted_date = Column(String, default="")
    sam_type = Column(String, default="")
    sam_link = Column(String, default="")
    poc_name = Column(String, default="")
    poc_email = Column(String, default="")
    poc_phone = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    # --- Added in redesign Phase 2 (all nullable, additive) ---
    sam_base_type = Column(String, nullable=True)        # notice type of the original notice
    sam_active = Column(String, nullable=True)           # "Yes"/"No" from SAM.gov
    sam_archive_date = Column(String, nullable=True)
    response_deadline_raw = Column(String, nullable=True)  # full SAM.gov value incl. time and zone
    pop_city = Column(String, nullable=True)
    pop_state = Column(String, nullable=True)
    pop_zip = Column(String, nullable=True)
    psc_code = Column(String, nullable=True)
    resource_links = Column(JSON, nullable=True)         # attachment URLs listed on the notice
    contacts = Column(JSON, nullable=True)               # every point of contact on the notice
    description_text = Column(Text, nullable=True)       # fetched description, not the link
    description_status = Column(String, nullable=True)   # fetched / unavailable / error / pending
    versions = Column(JSON, nullable=True)               # history of notices merged into this row
    superseded_by = Column(String, nullable=True)        # id of the row that replaced this one
    last_changed_at = Column(DateTime, nullable=True)

class NoticeAnalysis(Base):
    """Public, reusable analysis of one SAM.gov notice version. Never holds company data."""
    __tablename__ = "notice_analysis"
    id = Column(String, primary_key=True)                # notice id + content hash
    notice_id = Column(String, index=True)
    content_hash = Column(String)
    status = Column(String, default="pending")           # done / partial / failed
    data = Column(JSON, default=dict)                     # summary, requirements, documents reviewed
    model = Column(String, default="")
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    cost_usd = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

class CompanyAnalysis(Base):
    """Private bid recommendation for one company and one opportunity."""
    __tablename__ = "company_analysis"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True, nullable=False)
    opportunity_id = Column(String, index=True, nullable=False)
    input_hash = Column(String)
    data = Column(JSON, default=dict)
    model = Column(String, default="")
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    cost_usd = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

class AIUsage(Base):
    __tablename__ = "ai_usage"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True, nullable=True)   # null for shared public analysis
    kind = Column(String)
    model = Column(String)
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    cost_usd = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

class OppEvent(Base):
    """Things that happened to an opportunity: discovered, amended, deadline changed, stage changed."""
    __tablename__ = "opp_events"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True)
    opportunity_id = Column(String, index=True)
    kind = Column(String)
    detail = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

class UserVisit(Base):
    __tablename__ = "user_visits"
    user_id = Column(String, primary_key=True)
    previous_seen_at = Column(DateTime, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)

class BidChecklist(Base):
    __tablename__ = "bid_checklists"
    id = Column(String, primary_key=True)                # company_id:opportunity_id
    company_id = Column(String, index=True)
    opportunity_id = Column(String, index=True)
    items = Column(JSON, default=list)
    updated_at = Column(DateTime, default=datetime.utcnow)

class IngestStatus(Base):
    __tablename__ = "ingest_status"
    company_id = Column(String, primary_key=True)
    last_attempt_at = Column(DateTime, nullable=True)
    last_success_at = Column(DateTime, nullable=True)
    last_error = Column(String, nullable=True)
    last_counts = Column(JSON, default=dict)

class PublicNotice(Base):
    """Central copy of one public SAM.gov notice, shared by every account. Holds no company data."""
    __tablename__ = "public_notices"
    notice_id = Column(String, primary_key=True)
    group_key = Column(String, index=True)
    naics = Column(String, index=True)
    posted_date = Column(String, index=True)
    response_deadline = Column(String)
    active = Column(String)
    data = Column(JSON, default=dict)            # parsed fields, same shape the app uses for opportunities
    description_text = Column(Text, nullable=True)
    content_hash = Column(String)
    source = Column(String, default="extract")   # extract / api
    first_seen_at = Column(DateTime, default=datetime.utcnow, index=True)
    last_seen_at = Column(DateTime, default=datetime.utcnow)
    last_changed_at = Column(DateTime, default=datetime.utcnow, index=True)

class SyncRun(Base):
    """One run of a data integration. success_zero = it worked and found nothing new, which is not a failure."""
    __tablename__ = "sync_runs"
    id = Column(String, primary_key=True)
    kind = Column(String, index=True)             # extract / api / match / recovery
    trigger = Column(String, default="scheduled") # scheduled / manual / recovery
    status = Column(String, default="running")    # running / success / success_zero / failed
    started_at = Column(DateTime, default=datetime.utcnow, index=True)
    finished_at = Column(DateTime, nullable=True)
    counts = Column(JSON, default=dict)
    error_kind = Column(String, nullable=True)    # auth / rate_limit / network / http / parse / other
    error_detail = Column(String, nullable=True)  # never contains credentials
    attempts = Column(Integer, default=1)

class AdminAlert(Base):
    __tablename__ = "admin_alerts"
    id = Column(String, primary_key=True)
    kind = Column(String, index=True)
    message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    delivered = Column(String, default="log")     # log / email / failed

class CompanyAccess(Base):
    """Admin-controlled complimentary access (internal accounts, partners, approved exceptions). No Stripe needed."""
    __tablename__ = "company_access"
    company_id = Column(String, primary_key=True)
    complimentary = Column(Boolean, default=False)
    note = Column(String, default="")
    granted_by = Column(String, default="")
    granted_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)      # None = no end date
    updated_at = Column(DateTime, default=datetime.utcnow)

class CompanySetting(Base):
    """Per-company display and alert settings (geographic scope)."""
    __tablename__ = "company_settings"
    company_id = Column(String, primary_key=True)
    geo_scope = Column(String, nullable=True)         # None = default for the company's regions
    updated_at = Column(DateTime, default=datetime.utcnow)

class CompanySync(Base):
    """Per-company matching status for the central SAM.gov sync. Company data only; no credentials."""
    __tablename__ = "company_sync"
    company_id = Column(String, primary_key=True)
    first_matched_at = Column(DateTime, nullable=True)
    paused_since = Column(DateTime, nullable=True)     # access ended; matching paused until it returns
    last_backfill_at = Column(DateTime, nullable=True) # rows added before this are backfill: never in alerts or digests
    last_attempt_at = Column(DateTime, nullable=True)
    last_success_at = Column(DateTime, nullable=True)
    last_error = Column(String, nullable=True)
    last_counts = Column(JSON, default=dict)

class Project(Base):
    __tablename__ = "projects"
    id = Column(String, primary_key=True)
    company_id = Column(String, default="")
    name = Column(String, default="")
    client = Column(String, default="")
    value = Column(Float, default=0)
    year = Column(Integer, default=2024)
    scope = Column(Text, default="")

ADDED_COLUMNS = {"opportunities": ["sam_base_type VARCHAR","sam_active VARCHAR","sam_archive_date VARCHAR","response_deadline_raw VARCHAR",
    "pop_city VARCHAR","pop_state VARCHAR","pop_zip VARCHAR","psc_code VARCHAR","resource_links JSON","contacts JSON","description_text TEXT",
    "description_status VARCHAR","versions JSON","superseded_by VARCHAR","last_changed_at TIMESTAMP"]}

def migrate():
    """Additive only: adds new nullable columns to existing tables. Never drops or rewrites data."""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    with engine.begin() as c:
        for table, cols in ADDED_COLUMNS.items():
            if not insp.has_table(table): continue
            have = {x["name"] for x in insp.get_columns(table)}
            for col in cols:
                name = col.split()[0]
                if name not in have:
                    c.execute(text(f"ALTER TABLE {table} ADD COLUMN {col}"))
                    print(f"[DB] Added column {table}.{name}")

def init_db():
    if not engine: print("[DB] No DATABASE_URL"); return
    Base.metadata.create_all(engine)
    migrate()
    print("[DB] Tables created/verified")
