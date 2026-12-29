from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import text
from sqlalchemy.orm import Session as DbSession

from . import rules, service
from .config import settings
from .db import Base, Session, engine
from .domain import Check, Job, Vehicle
from .readers import LLMReader, Reader, RulesReader


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Sitecheck", lifespan=lifespan)


def get_db() -> Iterator[DbSession]:
    with Session() as db:
        yield db


@lru_cache
def get_reader() -> Reader:
    if settings.llm_api_key and settings.llm_model:
        return LLMReader(settings.llm_base_url, settings.llm_api_key, settings.llm_model)
    return RulesReader()


Db = Annotated[DbSession, Depends(get_db)]


class MessageIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class WorkspaceOut(BaseModel):
    id: str


class JobOut(Job):
    problems: list[str]


class PlanOut(BaseModel):
    today: date
    days: list[date]
    vehicles: list[Vehicle]
    jobs: list[JobOut]


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    parent_id: str | None
    message: str
    read_by: str
    status: str
    summary: str
    change: dict | None
    checks: list[Check]
    affected: list[str]
    suggestion_summary: str | None
    created_at: datetime
    decided_at: datetime | None


@app.exception_handler(service.NotFound)
def not_found(_: Request, error: service.NotFound):
    return JSONResponse({"detail": str(error)}, status_code=404)


@app.exception_handler(service.Conflict)
def conflict(_: Request, error: service.Conflict):
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.get("/api/health")
def health(db: Db) -> dict:
    db.execute(text("select 1"))
    return {"status": "ok"}


@app.post("/api/workspaces", status_code=201)
def create_workspace(db: Db) -> WorkspaceOut:
    return WorkspaceOut(id=service.create_workspace(db, date.today()))


@app.get("/api/workspaces/{workspace_id}/plan")
def get_plan(workspace_id: str, db: Db) -> PlanOut:
    plan = service.load_plan(db, workspace_id)
    return PlanOut(
        today=plan.today, days=plan.days, vehicles=list(plan.vehicles.values()),
        jobs=[JobOut(**j.model_dump(),
                     problems=[c.detail for c in rules.check_job(plan, j) if not c.ok])
              for j in plan.jobs.values()],
    )


@app.get("/api/workspaces/{workspace_id}/proposals", response_model=list[ProposalOut])
def get_history(workspace_id: str, db: Db):
    return service.history(db, workspace_id)


@app.post("/api/workspaces/{workspace_id}/messages", response_model=ProposalOut, status_code=201)
def post_message(workspace_id: str, body: MessageIn, db: Db, reader: Reader = Depends(get_reader)):
    return service.submit(db, workspace_id, body.text, reader)


@app.post("/api/workspaces/{workspace_id}/undo", response_model=ProposalOut)
def undo(workspace_id: str, db: Db):
    return service.undo(db, workspace_id)


@app.post("/api/workspaces/{workspace_id}/proposals/{proposal_id}/approve",
          response_model=ProposalOut)
def approve(workspace_id: str, proposal_id: str, db: Db):
    return service.approve(db, workspace_id, proposal_id)


@app.post("/api/workspaces/{workspace_id}/proposals/{proposal_id}/reject",
          response_model=ProposalOut)
def reject(workspace_id: str, proposal_id: str, db: Db):
    return service.reject(db, workspace_id, proposal_id)


@app.post("/api/workspaces/{workspace_id}/proposals/{proposal_id}/use-suggestion",
          response_model=ProposalOut)
def use_suggestion(workspace_id: str, proposal_id: str, db: Db):
    return service.use_suggestion(db, workspace_id, proposal_id)


# In production the built front end is served from here, so there's one thing to deploy.
static = Path(__file__).parent.parent / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True))
