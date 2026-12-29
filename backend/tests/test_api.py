import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.exc import IntegrityError

from app import service
from app.config import settings
from app.db import BookingRow

RAIN = "Rain forecast Tuesday, can we push Ashgrove to Thursday?"


def send(client, workspace, text):
    response = client.post(f"{workspace}/messages", json={"text": text})
    assert response.status_code == 201, response.text
    return response.json()


def decide(client, workspace, proposal, action):
    return client.post(f"{workspace}/proposals/{proposal['id']}/{action}")


def job(client, workspace, job_id):
    return next(j for j in client.get(f"{workspace}/plan").json()["jobs"] if j["id"] == job_id)


def test_blocked_message_to_approved_fix(client, workspace):
    asked = send(client, workspace, RAIN)
    assert asked["status"] == "blocked"
    assert decide(client, workspace, asked, "approve").status_code == 409

    fixed = decide(client, workspace, asked, "use-suggestion").json()
    assert fixed["status"] == "ready" and fixed["parent_id"] == asked["id"]
    assert job(client, workspace, "ashgrove")["vehicles"][2] == "t2"  # nothing moved yet

    assert decide(client, workspace, fixed, "approve").json()["status"] == "approved"
    assert job(client, workspace, "ashgrove")["vehicles"] == ["p1", "r1", "t3"]
    assert decide(client, workspace, fixed, "approve").status_code == 409  # only once


def test_unclear_message_changes_nothing(client, workspace):
    before = client.get(f"{workspace}/plan").json()
    proposal = send(client, workspace, "Sort the lads for the Murphy job")
    assert proposal["status"] == "needs_person" and proposal["change"] is None
    assert client.get(f"{workspace}/plan").json() == before


def test_breakdown_is_recorded_and_flags_the_jobs_it_breaks(client, workspace):
    proposal = send(client, workspace, "Tipper 3 is gone in for repair, won't be back till Friday")
    assert proposal["affected"] == ["Hilltop school on Wednesday needs Tipper 3"]
    decide(client, workspace, proposal, "approve")
    assert job(client, workspace, "hilltop")["problems"] == ["Tipper 3 is off the road"]
    assert job(client, workspace, "mill")["problems"] == []


def test_approval_is_refused_if_the_plan_changed_after_the_check(client, workspace):
    swap = send(client, workspace, "Put Tipper 3 on Station Street instead of Tipper 1")
    assert swap["status"] == "ready"
    decide(client, workspace, send(client, workspace, "Tipper 3 broke down"), "approve")
    response = decide(client, workspace, swap, "approve")
    assert response.status_code == 409 and "Tipper 3 is off the road" in response.json()["detail"]


def test_undo_puts_everything_back(client, workspace):
    before = client.get(f"{workspace}/plan").json()
    for text in ("Put Tipper 3 on Station Street instead of Tipper 1", "Tipper 2 broke down"):
        decide(client, workspace, send(client, workspace, text), "approve")
    assert client.post(f"{workspace}/undo").status_code == 200
    assert client.post(f"{workspace}/undo").status_code == 200
    assert client.get(f"{workspace}/plan").json() == before
    assert client.post(f"{workspace}/undo").status_code == 409


def test_one_workspace_cannot_touch_another(client, workspace):
    other = f"/api/workspaces/{client.post('/api/workspaces').json()['id']}"
    swap = send(client, workspace, "Put Tipper 3 on Station Street instead of Tipper 1")
    assert decide(client, other, swap, "approve").status_code == 404
    assert client.get(f"{other}/proposals").json() == []


@pytest.mark.parametrize("text", ["", "   ", "x" * 501])
def test_empty_or_huge_messages_are_refused(client, workspace, text):
    assert client.post(f"{workspace}/messages", json={"text": text}).status_code == 422


def test_message_limit(client, workspace, monkeypatch):
    monkeypatch.setattr(settings, "workspace_message_limit", 1)
    send(client, workspace, RAIN)
    assert client.post(f"{workspace}/messages", json={"text": RAIN}).status_code == 409


def test_text_rules_take_over_at_the_daily_model_limit(client, workspace, sessions, monkeypatch):
    class Model:
        name = "model"

        def read(self, message, plan):
            return service.RulesReader().read(message, plan)

    monkeypatch.setattr(settings, "llm_daily_limit", 1)
    workspace_id = workspace.rsplit("/", 1)[1]
    with sessions() as db:
        assert service.submit(db, workspace_id, RAIN, Model()).read_by == "model"
        assert service.submit(db, workspace_id, RAIN, Model()).read_by == "text rules"


def test_database_itself_refuses_a_double_booking(client, workspace, sessions):
    station = job(client, workspace, "station")
    with sessions() as db, pytest.raises(IntegrityError):
        db.add(BookingRow(workspace_id=workspace.rsplit("/", 1)[1], job_id="canal", position=9,
                          vehicle_id="p2", day=service.date.fromisoformat(station["day"])))
        db.flush()


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="needs Postgres row locks")
def test_two_people_approving_clashing_changes_at_once(client, workspace):
    """Both want Tipper 3 on Thursday. Both checks passed. Only one may win."""
    station = send(client, workspace, "Put Tipper 3 on Station Street instead of Tipper 1")
    ashgrove = decide(client, workspace, send(client, workspace, RAIN), "use-suggestion").json()
    with ThreadPoolExecutor(2) as pool:
        codes = pool.map(lambda p: decide(client, workspace, p, "approve").status_code,
                         (station, ashgrove))
    assert sorted(codes) == [200, 409]
