"""HTTP API. Run: uvicorn sqlguard.api:app --reload"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, ValidationError

from .db import create_demo_db
from .engine import Engine, RuleResult
from .router import LLMRouter, NoRuleMatched, route
from .rules import RULES, RuleCall

DB_PATH = Path(os.getenv("SQLGUARD_DB", "demo.db"))


def get_engine() -> Engine:
    if not DB_PATH.exists():
        create_demo_db(DB_PATH)
    return Engine(DB_PATH)


app = FastAPI(title="sql-guard-agent", version="0.1.0",
              description="Natural-language questions answered only by audited SQL rules.")


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.get("/health")
async def health():
    return {"ok": True, "llm": LLMRouter().enabled}


@app.get("/rules")
async def list_rules():
    return [r.schema_for_prompt() | {"title": r.title} for r in RULES.values()]


@app.post("/rules/{rule_id}", response_model=RuleResult)
async def run_rule(rule_id: str, params: dict | None = None):
    try:
        call = RuleCall(rule_id=rule_id, params=params or {}, routed_by="direct")
        return await get_engine().run(call)
    except ValidationError as e:
        raise HTTPException(422, detail=e.errors(include_url=False, include_context=False)) from None


@app.post("/ask", response_model=RuleResult)
async def ask(body: Ask):
    try:
        call = await route(body.question)
        return await get_engine().run(call)
    except NoRuleMatched as e:
        raise HTTPException(404, detail=str(e)) from None
    except ValidationError as e:
        raise HTTPException(422, detail=e.errors(include_url=False, include_context=False)) from None
