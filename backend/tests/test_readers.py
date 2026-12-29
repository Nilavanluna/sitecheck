import json

import httpx
import pytest

from app.domain import ChangeJob, ReadChangeJob, ReadUnclear, ReadVehicleOff
from app.readers import LLMReader, RulesReader, read_message, resolve


def llm(*replies):
    """An LLMReader whose model gives these replies in order. Also returns the requests it got."""
    sent, queue = [], list(replies)

    def handle(request):
        sent.append(json.loads(request.content))
        reply = queue.pop(0)
        if isinstance(reply, int):
            return httpx.Response(reply)
        return httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    return LLMReader("http://model/v1", "key", "test-model", client), sent


def test_rules_reader_takes_the_day_the_job_moves_to(plan):
    reading = RulesReader().read("Rain forecast Tuesday, can we push Ashgrove to Thursday?", plan)
    assert reading == ReadChangeJob(job="Ashgrove estate", day=plan.days[3])


@pytest.mark.parametrize("message", [
    "don't move Canal Road to Friday",
    "Swap Canal Road and Hilltop",
    "Can you sort the lads for the Murphy job",
    "",
])
def test_rules_reader_hands_unclear_messages_to_a_person(plan, message):
    assert isinstance(RulesReader().read(message, plan), ReadUnclear)


def test_valid_model_reply_is_used(plan):
    reader, _ = llm('{"type":"vehicle_off","vehicle":"Tipper 3","back_on":"2027-01-08"}')
    reading, name = read_message("t3 banjaxed", plan, reader)
    assert reading == ReadVehicleOff(vehicle="Tipper 3", back_on=plan.days[4])
    assert name == "test-model"


def test_model_gets_one_chance_to_fix_a_bad_reply(plan):
    reader, sent = llm('{"type":"move"}', '{"type":"unclear","reason":"No job named."}')
    assert read_message("hello", plan, reader)[0] == ReadUnclear(reason="No job named.")
    assert "didn't match the schema" in sent[1]["messages"][-1]["content"]


@pytest.mark.parametrize("replies", [("nonsense", "still nonsense"), (500,)])
def test_text_rules_take_over_when_the_model_fails(plan, replies):
    reader, _ = llm(*replies)
    reading, name = read_message("Move Canal Road to Friday", plan, reader)
    assert reading == ReadChangeJob(job="Canal Road car park", day=plan.days[4])
    assert name == "text rules (model unavailable)"


@pytest.mark.parametrize("reading", [
    ReadChangeJob(job="Murphy's farm", use_vehicles=("Tipper 1",)),
    ReadChangeJob(job="Canal Road car park", use_vehicles=("Tipper 9",)),
    ReadChangeJob(job="Mill Lane patching", use_vehicles=("Paver 1",)),
    ReadChangeJob(job="Canal Road car park"),
    ReadVehicleOff(vehicle="Digger"),
])
def test_names_that_are_not_on_the_plan_never_become_a_change(plan, reading):
    assert isinstance(resolve(reading, plan), ReadUnclear)


def test_a_new_machine_replaces_the_one_of_the_same_kind(plan):
    change = resolve(ReadChangeJob(job="station street", use_vehicles=("tipper 3",)), plan)
    assert change == ChangeJob(job_id="station", day=plan.days[3], vehicles=("p2", "r2", "t3"))
