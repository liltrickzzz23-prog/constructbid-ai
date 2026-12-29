"""Database models for ConstructBid AI v7."""
import os
from sqlalchemy import create_engine, Column, String, Float, Integer, Boolean, Text, DateTime, JSON, LargeBinary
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
    session_version = Column(Integer, default=0)   # raised on a password reset or change: every older sign-in stops working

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
    expires_on = Column(String, nullable=True)   # YYYY-MM-DD: insurance certificates, bonding letters, licenses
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

class PastPerformance(Base):
    """A reusable past performance record the contractor entered. Used in proposals only when they select it."""
    __tablename__ = "past_performance"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True, nullable=False)
    project_name = Column(String, default="")
    customer = Column(String, default="")
    location = Column(String, default="")
    contract_number = Column(String, default="")
    contract_value = Column(Float, nullable=True)
    start_date = Column(String, default="")
    end_date = Column(String, default="")
    scope = Column(Text, default="")
    work_performed = Column(Text, default="")
    outcome = Column(Text, default="")
    reference_name = Column(String, default="")
    reference_contact = Column(String, default="")
    confidential = Column(Boolean, default=False)     # never offered for automatic insertion; the contractor must pick it knowingly
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

class Proposal(Base):
    """A contractor's proposal draft for one opportunity. Sections are the contractor's own text: nothing rewrites them
    when the notice or its analysis changes."""
    __tablename__ = "proposals"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True, nullable=False)
    opportunity_id = Column(String, index=True, nullable=False)
    title = Column(String, default="")
    status = Column(String, default="draft")           # draft / ready / submitted
    sections = Column(JSON, default=list)
    forms = Column(JSON, default=list)                 # [{name, have, note}]
    acks = Column(JSON, default=dict)                  # {amendments: ["0001"], attachments_read: bool}
    picks = Column(JSON, default=dict)                 # {past_performance: [ids], snippets: [ids]}
    req_hash = Column(String, default="")              # requirement review fingerprint when the draft started
    kind = Column(String, default="")                  # quote / sealed_bid / proposal (app/propgen.response_kind)
    answers = Column(JSON, default=dict)               # contractor's answers to the section questions
    price_lines = Column(JSON, default=list)           # [{clin, description, qty, unit, unit_price}]
    signatures = Column(JSON, default=list)            # requirement ids the contractor marked as signed by an authorized person
    package = Column(JSON, default=dict)               # submission package state per document (app/package.py)
    baseline = Column(JSON, nullable=True)             # what the solicitation required when the draft started, updated as changes are handled (app/revisions.py)
    changes = Column(JSON, default=list)               # history of solicitation changes and how each was handled
    submissions = Column(JSON, default=list)           # every recorded submission, with what was open at the time
    version = Column(Integer, default=1)
    submitted_at = Column(String, nullable=True)
    submission_method = Column(String, default="")
    submission_ref = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

class OppDocument(Base):
    """A solicitation document the contractor attached to one opportunity (prototype). Read on this server only, never
    sent to an AI service or anyone else. data = the file as uploaded; pages = the text found, page by page."""
    __tablename__ = "opp_documents"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True, nullable=False)
    opportunity_id = Column(String, index=True, nullable=False)
    name = Column(String, default="")
    kind = Column(String, default="other")             # solicitation, sow, specification, amendment, wage, form, pricing, drawing, other
    file_type = Column(String, default="")
    size = Column(Integer, default=0)
    sha256 = Column(String, default="")
    data = Column(LargeBinary, nullable=True)
    status = Column(String, default="")                # read, partly_read, not_read
    detail = Column(JSON, default=dict)                # page counts, what couldn't be read and why
    pages = Column(JSON, default=list)
    findings = Column(JSON, default=list)              # possible requirements with page and quote
    events = Column(JSON, default=list)
    conflicts = Column(JSON, default=list)             # notice vs document, and how the contractor settled each
    reviewed_at = Column(DateTime, nullable=True)      # when a person said they read it
    created_at = Column(DateTime, default=datetime.utcnow)

class ProposalVersion(Base):
    __tablename__ = "proposal_versions"
    id = Column(String, primary_key=True)
    proposal_id = Column(String, index=True, nullable=False)
    company_id = Column(String, index=True, nullable=False)
    version = Column(Integer, default=1)
    sections = Column(JSON, default=list)
    note = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

class FieldProject(Base):
    __tablename__ = "field_projects"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True, nullable=False)
    name = Column(String, default="")
    location = Column(String, default="")
    opportunity_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class FieldReport(Base):
    """A daily field report. notes = the contractor's original words, kept unchanged. report = the editable structured
    report. revisions = earlier saved versions of the report."""
    __tablename__ = "field_reports"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True, nullable=False)
    project_id = Column(String, nullable=True)
    project_name = Column(String, default="")
    report_date = Column(String, default="")           # YYYY-MM-DD, the day the report covers
    notes = Column(Text, default="")
    report = Column(JSON, default=dict)                # {sections: [{key, title, text}], source}
    status = Column(String, default="draft")           # draft / final
    revisions = Column(JSON, default=list)
    created_by = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

class Notification(Base):
    """An in-app notification, and its email delivery state. Email delivery is decided by email_out's mode; while
    customer email is off, delivery is recorded as 'suppressed' (or 'captured' in tests), never sent."""
    __tablename__ = "notifications"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True, nullable=False)
    opportunity_id = Column(String, nullable=True)
    kind = Column(String, default="")                  # new_match / deadline / questions / site_visit / amendment / deadline_moved / cancelled / changed / doc_expiry
    title = Column(String, default="")
    detail = Column(JSON, nullable=True)               # {contract, why, when, next}: the four plain parts under the headline
    body = Column(Text, default="")
    link = Column(String, default="")
    dedupe_key = Column(String, index=True, unique=True)
    due_at = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    read_at = Column(DateTime, nullable=True)
    delivery = Column(String, default="pending")       # pending / suppressed / captured / sent / failed / skipped
    attempts = Column(Integer, default=0)
    last_error = Column(String, default="")

class NoticeWatch(Base):
    """What a company last saw of an opportunity, so changes (deadline moved, amendment, cancellation) are detected once."""
    __tablename__ = "notice_watch"
    id = Column(String, primary_key=True)              # company_id:opportunity_id
    company_id = Column(String, index=True)
    opportunity_id = Column(String, index=True)
    due_date = Column(String, default="")
    deadline_raw = Column(String, default="")
    sam_type = Column(String, default="")
    active = Column(String, default="")
    amendments = Column(JSON, default=list)
    content_hash = Column(String, default="")
    facts = Column(JSON, nullable=True)                # requirement snapshot (deadline, set-aside, forms, amendments, site visit, limits) to say what an amendment changed
    seen_at = Column(DateTime, default=datetime.utcnow)

class EntityCache(Base):
    __tablename__ = "entity_cache"
    id = Column(String, primary_key=True)
    cache_key = Column(String, nullable=False, index=True)
    payload = Column(JSON, default=list)
    fetched_at = Column(DateTime, default=datetime.utcnow)

class WatchedRecompete(Base):
    """An expiring contract a company is watching for its re-solicitation."""
    __tablename__ = "watched_recompetes"
    id = Column(String, primary_key=True)
    company_id = Column(String, index=True, nullable=False)
    award_id = Column(String, nullable=False)
    data = Column(JSON, default=dict)          # the record as shown when watched (incumbent, agency, value, end date)
    created_at = Column(DateTime, default=datetime.utcnow)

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
    certs_confirmed = Column(Boolean, nullable=True)   # the company said its certification list is complete
    profile_notes = Column(JSON, nullable=True)         # {field: "unknown" | "na"}: setup questions answered without a value
    work_types = Column(JSON, nullable=True)            # kinds of work wanted (construction, repair_alteration, rental...); None = construction defaults
    business_zip = Column(String, nullable=True)        # optional, only for showing distance limits in notices
    aggregate_bonding = Column(Float, nullable=True)    # optional aggregate bonding capacity
    pref_min_value = Column(Float, nullable=True)       # optional preferred job size range
    pref_max_value = Column(Float, nullable=True)
    role_pref = Column(String, nullable=True)           # prime / sub / both
    small_business = Column(Boolean, nullable=True)     # the company's own answer: small under its NAICS size standards
    uei = Column(String, nullable=True)                 # SAM.gov Unique Entity ID, for the capability statement
    cage_code = Column(String, nullable=True)
    website = Column(String, nullable=True)
    verified = Column(JSON, nullable=True)              # what a SAM.gov entity lookup returned, with its date and UEI; nothing else writes it
    max_travel_miles = Column(Integer, nullable=True)  # optional travel radius from business_zip; compared with approximate ZIP distances only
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
    pop_country = Column(String, nullable=True)
    description_text = Column(Text, nullable=True)       # fetched description, not the link
    description_status = Column(String, nullable=True)   # fetched / unavailable / error / pending
    versions = Column(JSON, nullable=True)               # history of notices merged into this row
    superseded_by = Column(String, nullable=True)        # id of the row that replaced this one
    last_changed_at = Column(DateTime, nullable=True)
    submitted_at = Column(String, nullable=True)       # date the company says it submitted its bid (YYYY-MM-DD)
    bid_amount = Column(Float, nullable=True)          # the company's own bid amount
    submission_ref = Column(String, nullable=True)     # confirmation number or note
    owner = Column(String, nullable=True)              # user id of the teammate responsible for this bid
    outcome_notes = Column(Text, nullable=True)        # loss or award debrief notes the company writes
    field_sources = Column(JSON, nullable=True)        # {field: {k, was, notice, at}}: fields whose source differs from the record's own (app/sources.py)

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
    weekly_report = Column(Boolean, default=True)     # Monday weekly report email
    notify_prefs = Column(JSON, nullable=True)        # deadline and change alert preferences and saved ids (see app/notify.py)
    proposal_defaults = Column(JSON, nullable=True)   # company-level proposal answers reused by every proposal (signer, contact, years...)
    updated_at = Column(DateTime, default=datetime.utcnow)

class LocalNotice(Base):
    """One state or local solicitation from an openly licensed source (app/dcsource.py). Never mixed with public_notices."""
    __tablename__ = "local_notices"
    id = Column(String, primary_key=True)
    source = Column(String, index=True); number_key = Column(String, index=True)
    data = Column(JSON, default=dict); content_hash = Column(String); status = Column(String); due_date = Column(String); is_work = Column(Boolean, default=False)
    first_seen_at = Column(DateTime, default=datetime.utcnow); last_seen_at = Column(DateTime, default=datetime.utcnow); last_changed_at = Column(DateTime, default=datetime.utcnow); gone_at = Column(DateTime, nullable=True)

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

ADDED_COLUMNS = {"opportunities": ["owner VARCHAR", "sam_base_type VARCHAR","sam_active VARCHAR","sam_archive_date VARCHAR","response_deadline_raw VARCHAR",
    "pop_city VARCHAR","pop_state VARCHAR","pop_zip VARCHAR","pop_country VARCHAR","psc_code VARCHAR","resource_links JSON","contacts JSON","description_text TEXT",
    "description_status VARCHAR","versions JSON","superseded_by VARCHAR","last_changed_at TIMESTAMP","submitted_at VARCHAR","bid_amount FLOAT","submission_ref VARCHAR","outcome_notes TEXT","field_sources JSON"],
    "documents": ["expires_on VARCHAR"], "companies": ["certs_confirmed BOOLEAN", "work_types JSON", "business_zip VARCHAR", "aggregate_bonding FLOAT", "pref_min_value FLOAT", "pref_max_value FLOAT", "role_pref VARCHAR", "small_business BOOLEAN", "uei VARCHAR", "cage_code VARCHAR", "website VARCHAR", "max_travel_miles INTEGER", "profile_notes JSON", "verified JSON"], "users": ["session_version INTEGER DEFAULT 0"], "company_settings": ["notify_prefs JSON", "proposal_defaults JSON"],
    "proposals": ["kind VARCHAR", "answers JSON", "price_lines JSON", "signatures JSON", "package JSON", "baseline JSON", "changes JSON", "submissions JSON"], "notice_watch": ["facts JSON"], "notifications": ["detail JSON"],
    "coverage_leads": ["consent_at TIMESTAMP", "removal_hash VARCHAR", "updated_at TIMESTAMP"]}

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

class StripeEvent(Base):
    """Every Stripe webhook event applied, by Stripe's event id: a repeated delivery is recognised and skipped, and an
    event older than the last one applied to the same company does not overwrite a newer billing state."""
    __tablename__ = "stripe_events"
    id = Column(String, primary_key=True)          # Stripe event id (evt_...)
    type = Column(String)
    created = Column(Integer, default=0)           # Stripe's event timestamp
    company_id = Column(String, index=True, nullable=True)
    applied = Column(String, default="")           # the plan status set, "stale", "ignored" or "no_company"
    processed_at = Column(DateTime, default=datetime.utcnow)

class IntakeAddress(Base):
    """A company's private forwarding address for bid emails (prototype). Only a hash of its secret part is stored."""
    __tablename__ = "intake_addresses"
    company_id = Column(String, primary_key=True)
    token_hash = Column(String, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class StagingSetting(Base):
    """Staging-only settings written by the preview pre-deploy (for example the Stripe sandbox's price and webhook
    signing secret). Production never reads or writes it."""
    __tablename__ = "staging_settings"
    key = Column(String, primary_key=True)
    value = Column(Text, default="")

class CoverageLead(Base):
    """A prospect who ran the market coverage check and asked to hear back. Nothing is emailed from here."""
    __tablename__ = "coverage_leads"
    id = Column(String, primary_key=True)
    email = Column(String, index=True)
    profile = Column(JSON, default=dict)
    result = Column(JSON, default=dict)        # verdict level and monthly numbers at the time
    created_at = Column(DateTime, default=datetime.utcnow)
    consent_at = Column(DateTime, nullable=True)       # when they ticked the consent box
    removal_hash = Column(String, nullable=True)       # sha256 of the removal code shown to them once; the code itself is never stored
    updated_at = Column(DateTime, default=datetime.utcnow)

class PasswordReset(Base):
    """One-time password reset links. Only a SHA-256 of the token is stored; links expire after an hour and work once."""
    __tablename__ = "password_resets"
    id = Column(String, primary_key=True)          # sha256 of the token
    user_id = Column(String, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class EmailLog(Base):
    """Every customer email attempt: sent, suppressed by the customer-email switch, rejected or failed. Recipient masked."""
    __tablename__ = "email_log"
    id = Column(String, primary_key=True)
    kind = Column(String, index=True)            # notification | onboarding | digest | weekly | test_*
    company_id = Column(String, nullable=True, index=True)
    to_masked = Column(String, default="")
    subject = Column(String, default="")
    status = Column(String, index=True)          # sent | suppressed_off | suppressed_not_test_address | rejected | error | no_key | no_address | bounced | complained | delivered
    detail = Column(String, default="")
    provider_id = Column(String, nullable=True, index=True)
    mode = Column(String, default="")
    is_test = Column(Boolean, default=False, index=True)   # admin test sends and customer "send test" clicks; never count toward schedules
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow)


class SentItem(Base):
    """One row per opportunity per email kind per company: an opportunity is alerted at most once and appears in at most
    one digest, whatever restarts, overlapping deploys or re-imports happen. Test sends are never recorded."""
    __tablename__ = "sent_items"
    company_id = Column(String, primary_key=True)
    kind = Column(String, primary_key=True)          # notification | digest
    ref = Column(String, primary_key=True)           # SAM.gov notice id, or the opportunity id for manual rows
    sent_at = Column(DateTime, default=datetime.utcnow, index=True)


class WebhookEvent(Base):
    """Every processed provider webhook event, by its delivery id, so a repeated delivery is never applied twice."""
    __tablename__ = "webhook_events"
    id = Column(String, primary_key=True)        # svix-id
    type = Column(String, default="")
    received_at = Column(DateTime, default=datetime.utcnow)


class OutageCredit(Base):
    """The outage-credit email for one account and the extension it earned on confirmed delivery (applied at most once)."""
    __tablename__ = "outage_credits"
    company_id = Column(String, primary_key=True)
    email_log_id = Column(String, nullable=True)
    provider_id = Column(String, nullable=True, index=True)
    sent_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    extended_from = Column(DateTime, nullable=True)
    extended_to = Column(DateTime, nullable=True)
    status = Column(String, default="")          # sent | suppressed_* | rejected | delivered | bounced | ...
    updated_at = Column(DateTime, default=datetime.utcnow)

def init_db():
    if not engine: print("[DB] No DATABASE_URL"); return
    Base.metadata.create_all(engine)
    migrate()
    from sqlalchemy import inspect as _insp, text as _t
    try:   # columns added after a table first shipped
        cols = {c["name"] for c in _insp(engine).get_columns("email_log")}
        if "is_test" not in cols:
            with engine.begin() as cn: cn.execute(_t("ALTER TABLE email_log ADD COLUMN is_test BOOLEAN DEFAULT FALSE"))
        cols = {c["name"] for c in _insp(engine).get_columns("company_settings")}
        if "weekly_report" not in cols:
            with engine.begin() as cn: cn.execute(_t("ALTER TABLE company_settings ADD COLUMN weekly_report BOOLEAN DEFAULT TRUE"))
    except Exception as e: print(f"[DB] email_log migration: {type(e).__name__}")
    print("[DB] Tables created/verified")
