from datetime import timedelta

from hypothesis import given
from hypothesis import strategies as st

from app import rules
from app.domain import ChangeJob
from app.seed import sample_plan

from .conftest import MONDAY


def failed(plan, change):
    return {c.rule for c in rules.check_change(plan, change) if not c.ok}


def move(plan, job_id, weekday, **swap):
    vehicles = tuple(swap.get(v, v) for v in plan.jobs[job_id].vehicles)
    return ChangeJob(job_id=job_id, day=plan.days[weekday], vehicles=vehicles)


def test_the_sample_plan_has_no_problems(plan):
    assert all(c.ok for job in plan.jobs.values() for c in rules.check_job(plan, job))


def test_cvrt_expiry_blocks_a_move_and_a_legal_tipper_is_offered(plan):
    asked = move(plan, "ashgrove", 3)
    assert failed(plan, asked) == {"CVRT"}
    assert rules.suggest(plan, asked) == move(plan, "ashgrove", 3, t2="t3")


def test_cvrt_is_still_valid_on_its_last_day(plan):
    assert "CVRT" not in failed(plan, move(plan, "ashgrove", 1))


def test_double_booked_crew_machine_and_missed_deadline(plan):
    assert failed(plan, move(plan, "millbrook", 4)) == {"Bookings", "Deadline"}
    assert failed(plan, move(plan, "millbrook", 2)) == {"Crew", "Bookings"}


def test_a_day_outside_the_week_is_refused(plan):
    change = ChangeJob(job_id="canal", day=MONDAY + timedelta(days=5),
                       vehicles=plan.jobs["canal"].vehicles)
    assert "Working day" in failed(plan, change)


def test_a_repair_blocks_until_the_day_it_is_back(plan):
    t3 = plan.vehicles["t3"].model_copy(update={"off_from": MONDAY, "back_on": plan.days[4]})
    plan = plan.model_copy(update={"vehicles": {**plan.vehicles, "t3": t3}})
    assert not rules.check_job(plan, plan.jobs["hilltop"])[4].ok
    assert rules.check_job(plan, plan.jobs["mill"])[4].ok


def test_the_machine_being_replaced_is_never_offered_back(plan):
    better = rules.suggest(plan, move(plan, "canal", 2, r1="r2"))
    assert better and "r1" not in better.vehicles


def test_no_suggestion_when_nothing_can_work(plan):
    off = {k: v.model_copy(update={"off_from": MONDAY}) if v.kind == "paver" else v
           for k, v in plan.vehicles.items()}
    plan = plan.model_copy(update={"vehicles": off})
    assert rules.suggest(plan, move(plan, "canal", 4)) is None


PLAN = sample_plan(MONDAY)
KIND = {k: [v.id for v in PLAN.vehicles.values() if v.kind == k]
        for k in ("paver", "roller", "tipper")}


@given(data=st.data(), off=st.sets(st.sampled_from(sorted(PLAN.vehicles)), max_size=3))
def test_every_suggestion_passes_every_rule(data, off):
    vehicles = {k: v.model_copy(update={"off_from": MONDAY}) if k in off else v
                for k, v in PLAN.vehicles.items()}
    plan = PLAN.model_copy(update={"vehicles": vehicles})
    job = plan.jobs[data.draw(st.sampled_from(sorted(plan.jobs)))]
    asked = ChangeJob(
        job_id=job.id, day=data.draw(st.sampled_from(plan.days)),
        vehicles=tuple(data.draw(st.sampled_from(KIND[plan.vehicles[v].kind]))
                       for v in job.vehicles))
    better = rules.suggest(plan, asked)
    if better:
        assert rules.passes(plan, better)
        assert (better.day, better.vehicles) != (job.day, job.vehicles)
