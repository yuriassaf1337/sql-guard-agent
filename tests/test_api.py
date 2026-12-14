import pytest
from fastapi.testclient import TestClient

from sqlguard.api import app
from sqlguard.mcp_server import mcp

client = TestClient(app)


def test_rules_listed():
    ids = {r["id"] for r in client.get("/rules").json()}
    assert ids == {"sales_total", "top_products", "stock_below", "overdue_invoices", "customer_orders"}


def test_ask_routes_and_runs():
    r = client.post("/ask", json={"question": "Quais os 3 produtos mais vendidos em 2026?"})
    assert r.status_code == 200
    body = r.json()
    assert body["rule_id"] == "top_products" and len(body["rows"]) == 3 and body["routed_by"] == "fallback"


def test_ask_unrelated_is_404():
    assert client.post("/ask", json={"question": "conte uma piada"}).status_code == 404


def test_direct_rule_bad_params_is_422():
    r = client.post("/rules/stock_below", json={"threshold": "DROP"})
    assert r.status_code == 422


def test_unknown_rule_is_422():
    assert client.post("/rules/delete_all", json={}).status_code == 422


@pytest.mark.asyncio
async def test_mcp_tools_registered():
    names = {t.name for t in await mcp.list_tools()}
    assert names == {"list_rules", "run_rule", "ask"}
