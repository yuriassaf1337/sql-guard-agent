"""Measure per-rule latency on the demo database. Writes docs/bench.json, used by scripts/figures.py."""
from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlguard.db import create_demo_db  # noqa: E402
from sqlguard.engine import Engine  # noqa: E402
from sqlguard.rules import RuleCall  # noqa: E402

CALLS = {
    "sales_total": {"start": "2026-01-01", "end": "2026-12-31"},
    "top_products": {"start": "2026-01-01", "end": "2026-12-31", "limit": 5},
    "stock_below": {"threshold": 20},
    "overdue_invoices": {"min_days": 1, "today": "2026-12-14"},
    "customer_orders": {"customer": "Café"},
}


def main(runs: int = 2000) -> None:
    db = create_demo_db(Path(tempfile.mkdtemp()) / "bench.db")
    eng = Engine(db)
    out = {}
    for rid, params in CALLS.items():
        call = RuleCall(rule_id=rid, params=params)
        eng.run_sync(call)  # warm up
        ms = []
        for _ in range(runs):
            t0 = time.perf_counter()
            eng.run_sync(call)
            ms.append((time.perf_counter() - t0) * 1000)
        ms.sort()
        out[rid] = {"p50": round(statistics.median(ms), 3), "p95": round(ms[int(len(ms) * 0.95) - 1], 3)}
    text = json.dumps(out, indent=2)
    (Path(__file__).resolve().parents[1] / "docs" / "bench.json").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
