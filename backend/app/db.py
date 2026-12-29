"""Tables. Each visitor gets a workspace, and every row belongs to one.

Two unique constraints back up the rules: even if two approvals land at the same moment, the
database itself refuses to book a machine or a crew twice on one day.
"""

from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import settings


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid4().hex


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


def workspace_key() -> Mapped[str]:
    return mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)


class WorkspaceRow(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    today: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)


class VehicleRow(Base):
    __tablename__ = "vehicles"
    workspace_id: Mapped[str] = workspace_key()
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(40))
    cvrt_until: Mapped[date | None]
    off_from: Mapped[date | None]
    back_on: Mapped[date | None]


class JobRow(Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("workspace_id", "crew", "day", name="one_job_per_crew_day"),)
    workspace_id: Mapped[str] = workspace_key()
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    short: Mapped[str] = mapped_column(String(40))
    crew: Mapped[str] = mapped_column(String(10))
    day: Mapped[date]
    deadline: Mapped[date]


class BookingRow(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint("workspace_id", "vehicle_id", "day", name="one_job_per_vehicle_day"),
        ForeignKeyConstraint(
            ["workspace_id", "job_id"], ["jobs.workspace_id", "jobs.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["workspace_id", "vehicle_id"], ["vehicles.workspace_id", "vehicles.id"],
            ondelete="CASCADE",
        ),
    )
    workspace_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[str] = mapped_column(String(20))
    day: Mapped[date]


class ProposalRow(Base):
    """One message and everything that happened to it. This is also the history."""

    __tablename__ = "proposals"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    parent_id: Mapped[str | None] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(String(500))
    read_by: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20))
    summary: Mapped[str] = mapped_column(String(400))
    change: Mapped[dict | None] = mapped_column(JSON)
    before: Mapped[dict | None] = mapped_column(JSON)
    checks: Mapped[list] = mapped_column(JSON, default=list)
    affected: Mapped[list] = mapped_column(JSON, default=list)
    suggestion: Mapped[dict | None] = mapped_column(JSON)
    suggestion_summary: Mapped[str | None] = mapped_column(String(400))
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)
    decided_at: Mapped[datetime | None]


class ModelUseRow(Base):
    __tablename__ = "model_use"
    day: Mapped[date] = mapped_column(primary_key=True)
    calls: Mapped[int] = mapped_column(default=0)


def make_engine(url: str):
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True)
    engine = create_engine(url, connect_args={"check_same_thread": False})
    event.listen(engine, "connect", lambda c, _: c.execute("PRAGMA foreign_keys=ON"))
    return engine


engine = make_engine(settings.sqlalchemy_url)
Session = sessionmaker(engine, expire_on_commit=False)
