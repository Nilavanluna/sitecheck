"""Fixed rules. No model, no database, no clock: same plan and change in, same answer out."""

from datetime import date
from itertools import product

from .domain import ChangeJob, Check, Job, Plan


def _day(d: date) -> str:
    return d.strftime("%A")


def _date(d: date) -> str:
    return f"{d:%A} {d.day} {d:%B}"


def apply(plan: Plan, change: ChangeJob) -> Plan:
    job = plan.jobs[change.job_id].model_copy(
        update={"day": change.day, "vehicles": change.vehicles}
    )
    return plan.model_copy(update={"jobs": {**plan.jobs, job.id: job}})


def check_job(plan: Plan, job: Job) -> list[Check]:
    same_day = [j for j in plan.jobs.values() if j.id != job.id and j.day == job.day]
    vehicles = [plan.vehicles[v] for v in job.vehicles]
    day = _day(job.day)

    def result(rule: str, problems: list[str], fine: str) -> Check:
        return Check(rule=rule, ok=not problems, detail=". ".join(problems) or fine)

    return [
        result(
            "Working day",
            [] if job.day in plan.days else [f"{_date(job.day)} isn't in this week's plan"],
            f"{day} is in this week's plan",
        ),
        result(
            "Crew",
            [f"Crew {job.crew} is at {j.name} on {day}" for j in same_day if j.crew == job.crew],
            f"Crew {job.crew} is free on {day}",
        ),
        result(
            "Bookings",
            [f"{v.name} is booked at {j.name}" for v in vehicles for j in same_day
             if v.id in j.vehicles],
            "No machine is booked twice",
        ),
        result(
            "CVRT",
            [f"{v.name}'s CVRT runs out after {_date(v.cvrt_until)}" for v in vehicles
             if v.cvrt_until and job.day > v.cvrt_until],
            "Every vehicle is in test",
        ),
        result(
            "Repairs",
            [f"{v.name} is off the road" for v in vehicles if v.is_off(job.day)],
            "No machine is off for repair",
        ),
        result(
            "Deadline",
            [] if job.day <= job.deadline
            else [f"Too late. The customer needs it by {_day(job.deadline)}"],
            f"The customer needs it by {_day(job.deadline)}",
        ),
    ]


def check_change(plan: Plan, change: ChangeJob) -> list[Check]:
    after = apply(plan, change)
    return check_job(after, after.jobs[change.job_id])


def passes(plan: Plan, change: ChangeJob) -> bool:
    return all(c.ok for c in check_change(plan, change))


def suggest(plan: Plan, asked: ChangeJob) -> ChangeJob | None:
    """Closest change to the one asked for that passes every rule, or None.

    Tries every day and every like-for-like machine. The search space is tiny (days x machines of
    the same kind), so trying them all is simple and never misses an answer. It won't offer back a
    machine the message asked to replace, or the plan exactly as it already is.
    """
    now = plan.jobs[asked.job_id]
    options = []
    for old, wanted in zip(now.vehicles, asked.vehicles, strict=True):
        kind = plan.vehicles[wanted].kind
        same_kind = sorted(v.id for v in plan.vehicles.values() if v.kind == kind)
        options.append([v for v in same_kind if wanted == old or v != old])

    best: tuple[tuple[int, int, date], ChangeJob] | None = None
    for day, *vehicles in product(plan.days, *options):
        change = ChangeJob(job_id=asked.job_id, day=day, vehicles=tuple(vehicles))
        if (day, change.vehicles) == (now.day, now.vehicles) or not passes(plan, change):
            continue
        swaps = sum(a != b for a, b in zip(change.vehicles, asked.vehicles, strict=True))
        cost = (abs((day - asked.day).days) * 2 + swaps, swaps, day)
        if best is None or cost < best[0]:
            best = (cost, change)
    return best[1] if best else None
