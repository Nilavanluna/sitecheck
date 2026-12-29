"""The plan and the only kinds of change that can be made to it."""

from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Vehicle(Frozen):
    id: str
    name: str
    kind: str
    cvrt_until: date | None = None  # last day the vehicle is in test; None if it needs no CVRT
    off_from: date | None = None
    back_on: date | None = None  # first day it can work again; None with off_from set = unknown

    def is_off(self, day: date) -> bool:
        if self.off_from is None or day < self.off_from:
            return False
        return self.back_on is None or day < self.back_on


class Job(Frozen):
    id: str
    name: str
    short: str  # what people on site call it
    crew: str
    day: date
    deadline: date
    vehicles: tuple[str, ...]


class Plan(Frozen):
    today: date
    vehicles: dict[str, Vehicle]
    jobs: dict[str, Job]

    @property
    def days(self) -> list[date]:
        """Monday to Friday of the planned week."""
        monday = self.today - timedelta(days=self.today.weekday())
        return [monday + timedelta(days=i) for i in range(5)]


# --- What a reader (language model or text rules) may say about a message ---


class ReadChangeJob(Frozen):
    type: Literal["change_job"] = "change_job"
    job: str
    day: date | None = None
    use_vehicles: tuple[str, ...] = ()


class ReadVehicleOff(Frozen):
    type: Literal["vehicle_off"] = "vehicle_off"
    vehicle: str
    back_on: date | None = None


class ReadUnclear(Frozen):
    type: Literal["unclear"] = "unclear"
    reason: str


Reading = Annotated[ReadChangeJob | ReadVehicleOff | ReadUnclear, Field(discriminator="type")]


# --- What the system can actually do. Every name is now a known id. ---


class ChangeJob(Frozen):
    type: Literal["change_job"] = "change_job"
    job_id: str
    day: date
    vehicles: tuple[str, ...]


class VehicleOff(Frozen):
    type: Literal["vehicle_off"] = "vehicle_off"
    vehicle_id: str
    off_from: date
    back_on: date | None = None


Change = Annotated[ChangeJob | VehicleOff, Field(discriminator="type")]


class Check(Frozen):
    rule: str
    ok: bool
    detail: str
