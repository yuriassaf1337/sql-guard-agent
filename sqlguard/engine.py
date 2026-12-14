"""Executes audited rules on a read-only connection. No other SQL path exists."""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from .rules import RULES, RuleCall

log = logging.getLogger("sqlguard.audit")
MAX_ROWS = 200


class RuleResult(BaseModel):
    rule_id: str
    title: str
    params: dict
    routed_by: str
    columns: list[str]
    rows: list[list]
    elapsed_ms: float


class Engine:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(self.db_path)

    def _connect(self) -> sqlite3.Connection:
        # mode=ro: even a bug in a rule cannot write to the database.
        return sqlite3.connect(f"file:{self.db_path.as_posix()}?mode=ro", uri=True)

    def run_sync(self, call: RuleCall) -> RuleResult:
        rule = RULES[call.rule_id]
        params = call.validated_params()  # raises pydantic.ValidationError on bad input
        bound = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in params.model_dump().items()}
        if "today" in bound and bound["today"] is None:
            bound["today"] = date.today().isoformat()
        t0 = time.perf_counter()
        with self._connect() as con:
            cur = con.execute(rule.sql, bound)
            cols = [c[0] for c in cur.description]
            rows = [list(r) for r in cur.fetchmany(MAX_ROWS)]
        ms = round((time.perf_counter() - t0) * 1000, 2)
        log.info("rule=%s params=%s routed_by=%s rows=%d ms=%s", rule.id, bound, call.routed_by, len(rows), ms)
        return RuleResult(rule_id=rule.id, title=rule.title, params=bound, routed_by=call.routed_by,
                          columns=cols, rows=rows, elapsed_ms=ms)

    async def run(self, call: RuleCall) -> RuleResult:
        return await asyncio.to_thread(self.run_sync, call)
