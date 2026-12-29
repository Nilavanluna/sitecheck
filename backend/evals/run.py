"""Measure how well a reader understands messages.

    python -m evals.run                # text rules
    python -m evals.run --reader llm   # the model set in .env

Three outcomes matter, and they aren't equally bad:
  right   the correct change, or correctly handed to a person
  missed  should have been a change, but was handed to a person (costs time)
  wrong   a change nobody asked for (costs trust; the target is zero)
"""

import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path

from app.config import settings
from app.domain import ReadUnclear
from app.readers import LLMReader, RulesReader, resolve
from app.seed import sample_plan


def outcome(expected: dict, got: dict) -> str:
    if got == expected:
        return "right"
    return "missed" if got["type"] == "unclear" else "wrong"


def simplify(change, plan) -> dict:
    if isinstance(change, ReadUnclear):
        return {"type": "unclear"}
    if change.type == "vehicle_off":
        return {"type": "vehicle_off", "vehicle": change.vehicle_id,
                "back": f"{change.back_on:%a}" if change.back_on else None}
    return {"type": "change_job", "job": change.job_id, "day": f"{change.day:%a}",
            "vehicles": list(change.vehicles)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reader", choices=["rules", "llm"], default="rules")
    if parser.parse_args().reader == "llm":
        if not (settings.llm_api_key and settings.llm_model):
            parser.error("set LLM_API_KEY and LLM_MODEL in .env first")
        reader = LLMReader(settings.llm_base_url, settings.llm_api_key, settings.llm_model)
    else:
        reader = RulesReader()

    plan = sample_plan(date(2027, 1, 4))
    cases = [json.loads(line) for line in
             (Path(__file__).parent / "messages.jsonl").read_text("utf-8").splitlines()]
    totals = Counter()
    for case in cases:
        try:
            got = simplify(resolve(reader.read(case["text"], plan), plan), plan)
        except Exception as error:  # a failed call is a miss, not a crash
            got = {"type": "unclear", "error": type(error).__name__}
        result = outcome(case["expect"], got)
        totals[result] += 1
        if result != "right":
            print(f"{result:7} {case['text']}\n        got {json.dumps(got)}")
    summary = ", ".join(f"{totals[k]} {k}" for k in ("right", "missed", "wrong"))
    print(f"\n{reader.name}: {summary} (of {len(cases)})")


if __name__ == "__main__":
    main()
