"""A made-up surfacing firm. It's always Monday morning of the current (or coming) week."""

from datetime import date, timedelta

from .domain import Job, Plan, Vehicle


def plan_monday(today: date) -> date:
    monday = today - timedelta(days=today.weekday())
    return monday + timedelta(days=7) if today.weekday() > 4 else monday


def sample_plan(today: date) -> Plan:
    mon, tue, wed, thu, fri = (plan_monday(today) + timedelta(days=i) for i in range(5))
    vehicles = [
        Vehicle(id="p1", name="Paver 1", kind="paver"),
        Vehicle(id="p2", name="Paver 2", kind="paver"),
        Vehicle(id="r1", name="Roller 1", kind="roller"),
        Vehicle(id="r2", name="Roller 2", kind="roller"),
        Vehicle(id="t1", name="Tipper 1", kind="tipper", cvrt_until=mon + timedelta(days=120)),
        Vehicle(id="t2", name="Tipper 2", kind="tipper", cvrt_until=tue),
        Vehicle(id="t3", name="Tipper 3", kind="tipper", cvrt_until=mon + timedelta(days=200)),
    ]
    rows = [
        ("millbrook", "Millbrook yard", "Millbrook", "A", mon, wed, ("p1", "r1", "t1")),
        ("ashgrove", "Ashgrove estate", "Ashgrove", "A", tue, thu, ("p1", "r1", "t2")),
        ("canal", "Canal Road car park", "Canal Road", "A", wed, fri, ("p1", "r1", "t1")),
        ("hilltop", "Hilltop school", "Hilltop", "B", wed, fri, ("p2", "r2", "t3")),
        ("station", "Station Street", "Station Street", "B", thu, fri, ("p2", "r2", "t1")),
        ("mill", "Mill Lane patching", "Mill Lane", "B", fri, fri, ("r1", "t3")),
    ]
    fields = ("id", "name", "short", "crew", "day", "deadline", "vehicles")
    jobs = [Job(**dict(zip(fields, row, strict=True))) for row in rows]
    return Plan(
        today=mon, vehicles={v.id: v for v in vehicles}, jobs={j.id: j for j in jobs}
    )
