"""Tests run on SQLite by default. Set TEST_DATABASE_URL to run them on Postgres, as CI does."""

import os
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import main
from app.db import Base, make_engine
from app.readers import RulesReader
from app.seed import sample_plan

MONDAY = date(2027, 1, 4)


@pytest.fixture
def plan():
    return sample_plan(MONDAY)


@pytest.fixture
def sessions(tmp_path):
    engine = make_engine(os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/test.db")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield sessionmaker(engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def client(sessions):
    def db():
        with sessions() as session:
            yield session

    main.app.dependency_overrides = {main.get_db: db, main.get_reader: RulesReader}
    yield TestClient(main.app)
    main.app.dependency_overrides = {}


@pytest.fixture
def workspace(client):
    return f"/api/workspaces/{client.post('/api/workspaces').json()['id']}"
