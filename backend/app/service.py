"""Everything that touches the database. Messages make proposals; only a person applies them."""

from datetime import date, timedelta

from pydantic import TypeAdapter
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import rules
from .config import settings
from .db import (
    BookingRow,
    JobRow,
    ModelUseRow,
    ProposalRow,
    VehicleRow,
    WorkspaceRow,
    new_id,
    now,
)
from .domain import Change, ChangeJob, Job, Plan, ReadUnclear, Vehicle, VehicleOff
from .readers import Reader, RulesReader, read_message, resolve
from .seed import sample_plan

CHANGE = TypeAdapter(Change)


class NotFound(Exception):
    pass


class Conflict(Exception):
    """The request made sense once, but not against the plan as it is now."""


def create_workspace(db: Session, today: date) -> str:
    cutoff = now() - timedelta(days=settings.workspace_days)
    db.execute(delete(WorkspaceRow).where(WorkspaceRow.created_at < cutoff))
    plan = sample_plan(today)
    workspace = WorkspaceRow(id=new_id(), today=plan.today)
    db.add(workspace)
    db.flush()
    db.add_all(VehicleRow(workspace_id=workspace.id, **v.model_dump())
               for v in plan.vehicles.values())
    db.add_all(JobRow(workspace_id=workspace.id, **j.model_dump(exclude={"vehicles"}))
               for j in plan.jobs.values())
    db.flush()
    for job in plan.jobs.values():
        _book(db, workspace.id, job.id, job.day, job.vehicles)
    db.commit()
    return workspace.id


def _lock(db: Session, workspace_id: str) -> WorkspaceRow:
    """Hold the workspace so two people can't change one plan at once (a no-op on SQLite)."""
    row = db.scalar(select(WorkspaceRow).where(WorkspaceRow.id == workspace_id).with_for_update())
    if not row:
        raise NotFound("That workspace doesn't exist or has expired.")
    return row


def load_plan(db: Session, workspace_id: str) -> Plan:
    workspace = db.get(WorkspaceRow, workspace_id)
    if not workspace:
        raise NotFound("That workspace doesn't exist or has expired.")
    mine = {"workspace_id": workspace_id}
    booked: dict[str, list[str]] = {}
    for b in db.scalars(select(BookingRow).filter_by(**mine).order_by(BookingRow.position)):
        booked.setdefault(b.job_id, []).append(b.vehicle_id)

    def fields(row, model) -> dict:
        return {f: getattr(row, f) for f in model.model_fields if hasattr(row, f)}

    vehicles = [Vehicle(**fields(v, Vehicle))
                for v in db.scalars(select(VehicleRow).filter_by(**mine).order_by(VehicleRow.id))]
    jobs = [Job(**fields(j, Job), vehicles=tuple(booked.get(j.id, ())))
            for j in db.scalars(
                select(JobRow).filter_by(**mine).order_by(JobRow.day, JobRow.crew))]
    return Plan(today=workspace.today, vehicles={v.id: v for v in vehicles},
                jobs={j.id: j for j in jobs})


def _book(db: Session, workspace_id: str, job_id: str, day: date, vehicles) -> None:
    db.execute(delete(BookingRow).filter_by(workspace_id=workspace_id, job_id=job_id))
    db.add_all(BookingRow(workspace_id=workspace_id, job_id=job_id, position=i, vehicle_id=v,
                          day=day) for i, v in enumerate(vehicles))
    db.flush()


def describe(plan: Plan, change: Change) -> str:
    if isinstance(change, VehicleOff):
        until = f"until {change.back_on:%A}" if change.back_on else "with no return date"
        return f"{plan.vehicles[change.vehicle_id].name} off the road {until}"
    job = plan.jobs[change.job_id]
    swaps = [f"{plan.vehicles[new].name} instead of {plan.vehicles[old].name}"
             for old, new in zip(job.vehicles, change.vehicles, strict=True) if old != new]
    using = f", using {' and '.join(swaps)}" if swaps else ""
    if change.day == job.day:
        return f"Keep {job.name} on {job.day:%A}{using}"
    return f"Move {job.name} from {job.day:%A} to {change.day:%A}{using}"


def _before(plan: Plan, change: Change) -> dict:
    """The current value of whatever the change would replace."""
    if isinstance(change, VehicleOff):
        v = plan.vehicles[change.vehicle_id]
        return {"off_from": v.off_from and v.off_from.isoformat(),
                "back_on": v.back_on and v.back_on.isoformat()}
    job = plan.jobs[change.job_id]
    return {"day": job.day.isoformat(), "vehicles": list(job.vehicles)}


def _propose(db: Session, workspace_id: str, plan: Plan, change: Change, message: str,
             read_by: str, parent_id: str | None = None) -> ProposalRow:
    row = ProposalRow(
        id=new_id(), workspace_id=workspace_id, parent_id=parent_id, message=message,
        read_by=read_by, status="ready", summary=describe(plan, change),
        change=change.model_dump(mode="json"), before=_before(plan, change), checks=[], affected=[],
    )
    if isinstance(change, VehicleOff):
        # A breakdown is a fact, not a request. It can't be refused, but it shows what it breaks.
        vehicle = plan.vehicles[change.vehicle_id].model_copy(
            update={"off_from": change.off_from, "back_on": change.back_on})
        row.affected = [f"{j.name} on {j.day:%A} needs {vehicle.name}"
                        for j in plan.jobs.values()
                        if vehicle.id in j.vehicles and vehicle.is_off(j.day)]
    else:
        checks = rules.check_change(plan, change)
        row.checks = [c.model_dump() for c in checks]
        if not all(c.ok for c in checks):
            row.status = "blocked"
            if better := rules.suggest(plan, change):
                row.suggestion = better.model_dump(mode="json")
                row.suggestion_summary = describe(plan, better)
    db.add(row)
    db.commit()
    return row


def _within_model_limit(db: Session) -> bool:
    today = now().date()
    row = db.scalar(select(ModelUseRow).where(ModelUseRow.day == today).with_for_update())
    if row is None:
        row = ModelUseRow(day=today, calls=0)
        db.add(row)
    if row.calls >= settings.llm_daily_limit:
        return False
    row.calls += 1
    try:
        db.commit()
    except IntegrityError:  # someone else created today's row first
        db.rollback()
        return _within_model_limit(db)
    return True


def submit(db: Session, workspace_id: str, message: str, reader: Reader) -> ProposalRow:
    plan = load_plan(db, workspace_id)
    sent = db.scalar(select(func.count()).select_from(ProposalRow)
                     .where(ProposalRow.workspace_id == workspace_id))
    if sent >= settings.workspace_message_limit:
        raise Conflict("This demo workspace is full. Start again to get a new one.")
    if not isinstance(reader, RulesReader) and not _within_model_limit(db):
        reader = RulesReader()
    reading, read_by = read_message(message, plan, reader)
    change = resolve(reading, plan)
    if isinstance(change, ReadUnclear):
        row = ProposalRow(id=new_id(), workspace_id=workspace_id, message=message, read_by=read_by,
                          status="needs_person", summary=change.reason[:400], checks=[],
                          affected=[])
        db.add(row)
        db.commit()
        return row
    return _propose(db, workspace_id, plan, change, message, read_by)


def _get(db: Session, workspace_id: str, proposal_id: str) -> ProposalRow:
    row = db.get(ProposalRow, proposal_id, populate_existing=True)
    if not row or row.workspace_id != workspace_id:
        raise NotFound("That proposal doesn't exist.")
    return row


def use_suggestion(db: Session, workspace_id: str, proposal_id: str) -> ProposalRow:
    """Turn the suggested fix into a proposal of its own. It still needs approving."""
    _lock(db, workspace_id)
    row = _get(db, workspace_id, proposal_id)
    if row.status != "blocked" or not row.suggestion:
        raise Conflict("There's no open suggestion on that proposal.")
    row.status, row.decided_at = "replaced", now()
    change = CHANGE.validate_python(row.suggestion)
    return _propose(db, workspace_id, load_plan(db, workspace_id), change, row.message,
                    row.read_by, parent_id=row.id)


def _write(db: Session, workspace_id: str, change: Change) -> None:
    if isinstance(change, VehicleOff):
        vehicle = db.get(VehicleRow, (workspace_id, change.vehicle_id))
        vehicle.off_from, vehicle.back_on = change.off_from, change.back_on
    else:
        db.get(JobRow, (workspace_id, change.job_id)).day = change.day
        _book(db, workspace_id, change.job_id, change.day, change.vehicles)
    db.flush()


def approve(db: Session, workspace_id: str, proposal_id: str) -> ProposalRow:
    """Apply a proposal, but only if it still holds against the plan as it is right now."""
    _lock(db, workspace_id)
    row = _get(db, workspace_id, proposal_id)
    if row.status != "ready":
        raise Conflict("That proposal can't be approved. It's blocked or already decided.")
    plan = load_plan(db, workspace_id)
    change = CHANGE.validate_python(row.change)
    if _before(plan, change) != row.before:
        raise Conflict("The plan has changed since this was checked. Send the message again.")
    if isinstance(change, ChangeJob) and not rules.passes(plan, change):
        failed = [c.detail for c in rules.check_change(plan, change) if not c.ok]
        raise Conflict("The plan has changed since this was checked. " + ". ".join(failed) + ".")
    try:
        _write(db, workspace_id, change)
        row.status, row.decided_at = "approved", now()
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise Conflict("That would book a machine or crew twice.") from error
    return row


def reject(db: Session, workspace_id: str, proposal_id: str) -> ProposalRow:
    _lock(db, workspace_id)
    row = _get(db, workspace_id, proposal_id)
    if row.status not in ("ready", "blocked"):
        raise Conflict("That proposal is already decided.")
    row.status, row.decided_at = "rejected", now()
    db.commit()
    return row


def undo(db: Session, workspace_id: str) -> ProposalRow:
    """Put back what the last approved change replaced."""
    _lock(db, workspace_id)
    row = db.scalar(select(ProposalRow)
                    .where(ProposalRow.workspace_id == workspace_id,
                           ProposalRow.status == "approved")
                    .order_by(ProposalRow.decided_at.desc()).limit(1))
    if not row:
        raise Conflict("There's nothing to undo.")
    try:
        if row.change["type"] == "vehicle_off":
            vehicle = db.get(VehicleRow, (workspace_id, row.change["vehicle_id"]))
            old = Vehicle(id="", name="", kind="", **row.before)
            vehicle.off_from, vehicle.back_on = old.off_from, old.back_on
        else:
            _write(db, workspace_id, CHANGE.validate_python({**row.change, **row.before}))
        row.status = "undone"
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise Conflict("That slot has been taken since, so it can't be undone.") from error
    return row


def history(db: Session, workspace_id: str) -> list[ProposalRow]:
    return list(db.scalars(select(ProposalRow).where(ProposalRow.workspace_id == workspace_id)
                           .order_by(ProposalRow.created_at.desc()).limit(50)))
