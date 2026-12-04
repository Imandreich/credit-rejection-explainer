import json
from datetime import datetime, timezone
from sqlalchemy import create_engine, String, DateTime, Float, Text, Integer, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from app.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

class Base(DeclarativeBase): pass

class AuditRecord(Base):
    __tablename__ = "audit_log"
    application_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True)
    client_ip: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    applicant_json: Mapped[str] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(String(16))
    probability_default: Mapped[float | None] = mapped_column(Float, nullable=True)
    shap_top_json: Mapped[str] = mapped_column(Text, default="[]")
    allowed_factors_json: Mapped[str] = mapped_column(Text, default="[]")
    explanation_mode: Mapped[str] = mapped_column(String(24), default="")
    explanation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    llm_attempts: Mapped[int] = mapped_column(Integer, default=0)
    llm_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    police_verdicts_json: Mapped[str] = mapped_column(Text, default="[]")
    consistency: Mapped[float | None] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)

def init_db(): Base.metadata.create_all(bind=engine)
def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()
def json_dump(value): return json.dumps(value, ensure_ascii=False, default=str)
def get_record(db, application_id): return db.get(AuditRecord, application_id)
