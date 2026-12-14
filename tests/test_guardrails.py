import sqlite3

import pytest
from pydantic import ValidationError

from sqlguard.rules import RuleCall


def test_unknown_rule_rejected():
    with pytest.raises(ValidationError):
        RuleCall(rule_id="drop_everything", params={})


def test_extra_params_rejected(engine):
    with pytest.raises(ValidationError):
        engine.run_sync(RuleCall(rule_id="stock_below", params={"threshold": 5, "sql": "DELETE FROM products"}))


def test_bad_types_rejected(engine):
    with pytest.raises(ValidationError):
        engine.run_sync(RuleCall(rule_id="sales_total", params={"start": "1; DROP TABLE orders", "end": "2026-01-31"}))


def test_out_of_range_rejected(engine):
    with pytest.raises(ValidationError):
        engine.run_sync(RuleCall(rule_id="top_products", params={"start": "2026-01-01", "end": "2026-01-31", "limit": 10_000}))


def test_injection_in_text_param_is_just_data(engine, db_path):
    evil = "x'; DROP TABLE orders; --"
    res = engine.run_sync(RuleCall(rule_id="customer_orders", params={"customer": evil}))
    assert res.rows == []
    with sqlite3.connect(db_path) as con:
        assert con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] > 0


def test_connection_is_read_only(engine):
    with engine._connect() as con, pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM orders")


def test_results_match_hand_written_sql(engine, db_path):
    res = engine.run_sync(RuleCall(rule_id="sales_total", params={"start": "2026-03-01", "end": "2026-03-31"}))
    with sqlite3.connect(db_path) as con:
        n, total = con.execute("SELECT COUNT(*), ROUND(SUM(total),2) FROM orders WHERE created_at LIKE '2026-03-%'").fetchone()
    assert res.rows == [[n, total]]
