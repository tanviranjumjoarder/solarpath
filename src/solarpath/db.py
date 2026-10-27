"""Tables (SQLAlchemy 2) and engine setup: SQLite in WAL mode, audit table append-only."""
from __future__ import annotations

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

SLOTS = ("APP", "EQS", "SLD", "PMT", "HND", "CLR")  # five evidence slots (AS-06) + clarification correspondence
ROLES = ("coordinator", "reviewer", "maintainer", "admin")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "user_account"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(16))
    pw_hash: Mapped[str] = mapped_column(String(256))


class Project(Base):
    __tablename__ = "project"
    id: Mapped[int] = mapped_column(primary_key=True)
    installer_project_id: Mapped[str] = mapped_column(String(64), default="")
    property_alias: Mapped[str] = mapped_column(String(64), default="")
    service_address: Mapped[str] = mapped_column(String(200), default="")
    jurisdiction: Mapped[str] = mapped_column(String(100), default="")
    utility: Mapped[str] = mapped_column(String(100), default="")
    program: Mapped[str] = mapped_column(String(100), default="")
    system_type: Mapped[str] = mapped_column(String(100), default="")
    storage: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    checkpoint: Mapped[str] = mapped_column(String(32), default="")
    state: Mapped[str] = mapped_column(String(24), default="Collecting")
    rule_pack: Mapped[str] = mapped_column(String(16), default="RP-1.0")
    members: Mapped[list[Membership]] = relationship(back_populates="project")


class Membership(Base):
    __tablename__ = "membership"
    __table_args__ = (UniqueConstraint("project_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id"))
    role: Mapped[str] = mapped_column(String(16))
    project: Mapped[Project] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


class DocumentVersion(Base):
    __tablename__ = "document_version"
    # FR-05: the same bytes in the same project are one version.
    __table_args__ = (UniqueConstraint("project_id", "sha256"), UniqueConstraint("project_id", "slot", "version"))
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    slot: Mapped[str] = mapped_column(String(8))
    version: Mapped[int] = mapped_column(Integer)
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("document_version.id"), nullable=True)
    filename: Mapped[str] = mapped_column(String(255))
    uploader_id: Mapped[int] = mapped_column(ForeignKey("user_account.id"))
    received_utc: Mapped[str] = mapped_column(String(40))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    pages: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16), default="Queued")  # SM-02
    suggested_slot: Mapped[str | None] = mapped_column(String(8), nullable=True)  # slot check (AIR-02 b)
    suggested_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
    uploader: Mapped[User] = relationship()


class Job(Base):
    """One extraction job per registered version (worker arrives in Increment B)."""

    __tablename__ = "job"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    document_id: Mapped[int] = mapped_column(ForeignKey("document_version.id"))  # reruns add jobs
    state: Mapped[str] = mapped_column(String(16), default="Queued")  # Queued Processing Succeeded Failed Recoverable
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lease_until: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error: Mapped[str] = mapped_column(String(200), default="")
    quarantined: Mapped[bool] = mapped_column(Boolean, default=False)


class Observation(Base):
    """A candidate value. It starts Unreviewed and is never an accepted fact (FR-07)."""

    __tablename__ = "observation"
    __table_args__ = (UniqueConstraint("job_id", "field"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    document_id: Mapped[int] = mapped_column(ForeignKey("document_version.id"))
    job_id: Mapped[int] = mapped_column(ForeignKey("job.id"))
    run_id: Mapped[str] = mapped_column(String(40))
    extractor: Mapped[str] = mapped_column(String(32))
    extractor_version: Mapped[str] = mapped_column(String(16))
    field: Mapped[str] = mapped_column(String(48))
    raw_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    claimed_status: Mapped[str] = mapped_column(String(16))
    value_status: Mapped[str] = mapped_column(String(16))
    page: Mapped[int] = mapped_column(Integer)
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    literal_support: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    normalized: Mapped[str | None] = mapped_column(String(200), nullable=True)
    unit_status: Mapped[str] = mapped_column(String(20), default="Ok")
    review_state: Mapped[str] = mapped_column(String(16), default="Unreviewed")
    explanation: Mapped[str] = mapped_column(String(300), default="")


class Quarantine(Base):
    """Rejected extractor output. Holds a hash and the validation errors, not the output itself."""

    __tablename__ = "quarantine"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("job.id"))
    payload_sha256: Mapped[str] = mapped_column(String(64))
    errors: Mapped[list] = mapped_column(JSON, default=list)


class AuditEvent(Base):
    __tablename__ = "audit_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    utc: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(48))
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    affected: Mapped[dict] = mapped_column(JSON, default=dict)
    versions: Mapped[dict] = mapped_column(JSON, default=dict)
    reason: Mapped[str] = mapped_column(String(200), default="")
    outcome: Mapped[str] = mapped_column(String(16))


class DocumentWarning(Base):
    """Instruction-like text found in a document. It is untrusted content and is only ever flagged."""

    __tablename__ = "document_warning"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    document_id: Mapped[int] = mapped_column(ForeignKey("document_version.id"))
    page: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(32), default="instruction_like")


class ReviewDecision(Base):
    """Append-only reviewer decision on one observation (FR-14, NFR-04)."""

    __tablename__ = "review_decision"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    observation_id: Mapped[int] = mapped_column(ForeignKey("observation.id"))
    document_id: Mapped[int] = mapped_column(ForeignKey("document_version.id"))
    field: Mapped[str] = mapped_column(String(48))
    action: Mapped[str] = mapped_column(String(12))  # accept reject correct manual
    actor: Mapped[str] = mapped_column(String(64))
    utc: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(String(300))
    raw_at_decision: Mapped[str | None] = mapped_column(String(500), nullable=True)
    corrected_raw: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("document_version.id"), nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Flag(Base):
    """A documentary finding. Open/Closed is derived from the rule result, never from a task."""

    __tablename__ = "flag"
    __table_args__ = (UniqueConstraint("project_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    key: Mapped[str] = mapped_column(String(120))
    rule_id: Mapped[str] = mapped_column(String(8))
    severity: Mapped[str] = mapped_column(String(20))
    field: Mapped[str] = mapped_column(String(60))
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    docs: Mapped[list] = mapped_column(JSON, default=list)
    sources: Mapped[list] = mapped_column(JSON, default=list)
    message: Mapped[str] = mapped_column(String(400), default="")
    cited_sources: Mapped[list] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(8), default="Open")
    opened_utc: Mapped[str] = mapped_column(String(40))
    closed_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class FlagAck(Base):
    __tablename__ = "flag_ack"
    id: Mapped[int] = mapped_column(primary_key=True)
    flag_id: Mapped[int] = mapped_column(ForeignKey("flag.id"))
    actor: Mapped[str] = mapped_column(String(64))
    utc: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(String(300))


class Task(Base):
    __tablename__ = "task"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    flag_id: Mapped[int | None] = mapped_column(ForeignKey("flag.id"), nullable=True)  # None: re-review task
    action: Mapped[str] = mapped_column(String(300))
    owner_id: Mapped[int] = mapped_column(ForeignKey("user_account.id"))
    due: Mapped[str] = mapped_column(String(10))  # ISO date
    state: Mapped[str] = mapped_column(String(8), default="Open")
    created_utc: Mapped[str] = mapped_column(String(40))
    closed_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    owner: Mapped[User] = relationship()


class ReadinessDecision(Base):
    """Append-only internal readiness decision. It never touches external milestones (R-13)."""

    __tablename__ = "readiness_decision"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    actor: Mapped[str] = mapped_column(String(64))
    utc: Mapped[str] = mapped_column(String(40))
    outcome: Mapped[str] = mapped_column(String(12))
    versions: Mapped[dict] = mapped_column(JSON, default=dict)
    rule_pack: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(300))
    unconfirmed: Mapped[list] = mapped_column(JSON, default=list)
    context: Mapped[dict] = mapped_column(JSON, default=dict)


class ReportSnapshot(Base):
    """An exported report. The file is write-once; Current/Superseded is derived, never written to the file."""

    __tablename__ = "report_snapshot"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    decision_id: Mapped[int] = mapped_column(ForeignKey("readiness_decision.id"))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    created_utc: Mapped[str] = mapped_column(String(40))
    complete: Mapped[bool] = mapped_column(Boolean, default=False)


class RulePackVersion(Base):
    __tablename__ = "rule_pack_version"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    status: Mapped[str] = mapped_column(String(10))  # Proposed Active Retired
    proposed_by: Mapped[str] = mapped_column(String(64))
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    change_reason: Mapped[str] = mapped_column(String(300))
    rules: Mapped[list] = mapped_column(JSON, default=list)
    created_utc: Mapped[str] = mapped_column(String(40))
    activated_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class ExplanationDraft(Base):
    __tablename__ = "explanation_draft"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    flag_id: Mapped[int] = mapped_column(ForeignKey("flag.id"))
    kind: Mapped[str] = mapped_column(String(10))  # ai | template
    text: Mapped[str] = mapped_column(String(1200))
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    state: Mapped[str] = mapped_column(String(10), default="Draft")  # Draft Approved
    author: Mapped[str] = mapped_column(String(64))
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AiCall(Base):
    """Provenance of one GenAI call (AIR-09): versions, tokens, cost, outcome. Never prompt or document text."""

    __tablename__ = "ai_call"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    document_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    flag_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    utc: Mapped[str] = mapped_column(String(40))
    capability: Mapped[str] = mapped_column(String(12))
    model: Mapped[str] = mapped_column(String(40))
    served_by: Mapped[str] = mapped_column(String(40), default="")
    prompt_version: Mapped[str] = mapped_column(String(20))
    schema_version: Mapped[str] = mapped_column(String(40))
    rule_pack: Mapped[str] = mapped_column(String(16))
    document_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[str] = mapped_column(String(20), default="0")
    outcome: Mapped[str] = mapped_column(String(24))


MILESTONES = ("city_final_inspection", "fpl_application_status", "bidirectional_meter", "permission_to_operate")


class ExternalMilestone(Base):
    __tablename__ = "external_milestone"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    kind: Mapped[str] = mapped_column(String(32))
    value: Mapped[str] = mapped_column(String(100))
    date: Mapped[str] = mapped_column(String(10))
    source_document_id: Mapped[int] = mapped_column(ForeignKey("document_version.id"))  # required (FR-22)
    actor: Mapped[str] = mapped_column(String(64))
    utc: Mapped[str] = mapped_column(String(40))


_TRIGGERS = (
    "CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_event "
    "BEGIN SELECT RAISE(ABORT, 'audit_event is append-only'); END",
    "CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_event "
    "BEGIN SELECT RAISE(ABORT, 'audit_event is append-only'); END",
) + tuple(
    f"CREATE TRIGGER IF NOT EXISTS {tbl}_no_{op.lower()} BEFORE {op} ON {tbl} "
    f"BEGIN SELECT RAISE(ABORT, '{tbl} is append-only'); END"
    for tbl in ("review_decision", "flag_ack", "readiness_decision") for op in ("UPDATE", "DELETE")
)


def make_session_factory(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        conn.isolation_level = None  # SQLAlchemy emits BEGIN itself (see _begin)
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    @event.listens_for(engine, "begin")
    def _begin(conn):
        # Every transaction takes the write lock up front. A deferred transaction that reads and then writes
        # fails with "database is locked" when another writer committed in between; this single-machine demo
        # prefers serialized writers (ADR-03), and it is what makes the readiness guard atomic (FR-17).
        conn.exec_driver_sql("BEGIN IMMEDIATE")

    Base.metadata.create_all(engine)
    with engine.begin() as c:
        for t in _TRIGGERS:
            c.exec_driver_sql(t)
    return sessionmaker(engine, expire_on_commit=False)
