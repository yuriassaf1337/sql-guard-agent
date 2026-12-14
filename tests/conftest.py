from datetime import date

import pytest

from sqlguard import api
from sqlguard.db import create_demo_db
from sqlguard.engine import Engine

TODAY = date(2026, 12, 14)


@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    return create_demo_db(tmp_path_factory.mktemp("db") / "demo.db")


@pytest.fixture
def engine(db_path):
    return Engine(db_path)


@pytest.fixture(autouse=True)
def no_llm(monkeypatch, db_path):
    for k in ("SQLGUARD_LLM_BASE_URL", "SQLGUARD_LLM_MODEL", "SQLGUARD_LLM_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(api, "DB_PATH", db_path)
