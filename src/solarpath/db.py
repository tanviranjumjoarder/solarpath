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
    uploader: Mapped[User] = relationship()


class Job(Base):
    """One extraction job per registered version (worker arrives in Increment B)."""

    __tablename__ = "job"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"))
    document_id: Mapped[int] = mapped_column(ForeignKey("document_version.id"), unique=True)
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


_TRIGGERS = (
    "CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_event "
    "BEGIN SELECT RAISE(ABORT, 'audit_event is append-only'); END",
    "CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_event "
    "BEGIN SELECT RAISE(ABORT, 'audit_event is append-only'); END",
)


def make_session_factory(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    with engine.begin() as c:
        for t in _TRIGGERS:
            c.exec_driver_sql(t)
    return sessionmaker(engine, expire_on_commit=False)
