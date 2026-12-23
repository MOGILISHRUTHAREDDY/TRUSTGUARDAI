"""Optional single-operator metadata history. SQL persistence is opt-in."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, String, create_engine, delete, make_url, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class HistoryEntry(Base):
    __tablename__ = "analysis_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    level: Mapped[str] = mapped_column(String(20))
    score: Mapped[float | None] = mapped_column(Float)
    model_version: Mapped[str | None] = mapped_column(String(64))


class History:
    def __init__(self, url: str):
        parsed = make_url(url)
        if parsed.get_backend_name() == "postgresql":
            if parsed.drivername == "postgresql":
                parsed = parsed.set(drivername="postgresql+psycopg")
            connect_args = {"connect_timeout": 3, "options": "-c statement_timeout=4000 -c lock_timeout=3000"}
        elif parsed.get_backend_name() == "sqlite":
            connect_args = {"timeout": 4}
        else:
            raise ValueError("History supports a PostgreSQL or SQLite connection.")
        self.engine = create_engine(parsed, pool_pre_ping=True, connect_args=connect_args)

    def write(self, result: dict):
        with Session(self.engine) as session:
            session.add(HistoryEntry(
                id=result["id"], kind=result["kind"], created_at=datetime.now(timezone.utc),
                level=result["risk"]["level"], score=result["risk"]["score"],
                model_version=next((module["version"] for module in result["modules"] if module["version"]), None),
            ))
            session.commit()

    def list(self):
        with Session(self.engine) as session:
            rows = session.scalars(select(HistoryEntry).order_by(HistoryEntry.created_at.desc()).limit(100))
            return [{key: getattr(row, key) for key in ("id", "kind", "created_at", "level", "score", "model_version")}
                    for row in rows]

    def clear(self, entry_id: str | None):
        statement = delete(HistoryEntry)
        if entry_id:
            statement = statement.where(HistoryEntry.id == entry_id)
        with Session(self.engine) as session:
            session.execute(statement)
            session.commit()
