"""Catalog of audited SQL rules.

The model never writes SQL. It can only pick one rule from this catalog and fill
its typed parameters; Pydantic validates them before anything touches the database.
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoParams(Params):
    pass


class Period(Params):
    start: date = Field(description="First day, inclusive (YYYY-MM-DD)")
    end: date = Field(description="Last day, inclusive (YYYY-MM-DD)")


class TopProducts(Period):
    limit: int = Field(5, ge=1, le=20, description="How many products")


class StockBelow(Params):
    threshold: int = Field(10, ge=0, le=10_000, description="Units in stock")


class OverdueInvoices(Params):
    min_days: int = Field(1, ge=1, le=365, description="Minimum days overdue")
    today: date | None = Field(None, description="Reference date; defaults to today")


class CustomerOrders(Params):
    customer: str = Field(min_length=2, max_length=80, description="Customer name or part of it")


class Rule(BaseModel):
    id: str
    title: str
    description: str
    params: type[Params]
    sql: str
    keywords: tuple[str, ...]  # used by the offline fallback router

    def schema_for_prompt(self) -> dict:
        return {"id": self.id, "description": self.description,
                "params": self.params.model_json_schema().get("properties", {})}


RULES: dict[str, Rule] = {r.id: r for r in [
    Rule(
        id="sales_total",
        title="Sales total for a period",
        description="Total revenue and number of orders between two dates.",
        params=Period,
        sql="""SELECT COUNT(*) AS orders, ROUND(COALESCE(SUM(total), 0), 2) AS revenue
               FROM orders WHERE date(created_at) BETWEEN :start AND :end""",
        keywords=("faturam", "faturou", "vend", "receita", "revenue", "sales"),
    ),
    Rule(
        id="top_products",
        title="Best-selling products",
        description="Products ranked by units sold between two dates.",
        params=TopProducts,
        sql="""SELECT p.name, SUM(oi.quantity) AS units, ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
               FROM order_items oi JOIN orders o ON o.id = oi.order_id JOIN products p ON p.id = oi.product_id
               WHERE date(o.created_at) BETWEEN :start AND :end
               GROUP BY p.id ORDER BY units DESC LIMIT :limit""",
        keywords=("mais vendido", "mais vendidos", "top", "ranking", "best", "best-selling", "campeões"),
    ),
    Rule(
        id="stock_below",
        title="Low stock",
        description="Products whose stock is below a threshold.",
        params=StockBelow,
        sql="""SELECT name, stock FROM products WHERE stock < :threshold ORDER BY stock ASC""",
        keywords=("estoque", "stock", "acabando", "repor", "inventory"),
    ),
    Rule(
        id="overdue_invoices",
        title="Overdue invoices",
        description="Unpaid invoices past their due date, with days overdue.",
        params=OverdueInvoices,
        sql="""SELECT c.name AS customer, i.amount, i.due_date,
                      CAST(julianday(:today) - julianday(i.due_date) AS INTEGER) AS days_overdue
               FROM invoices i JOIN customers c ON c.id = i.customer_id
               WHERE i.paid_at IS NULL AND julianday(:today) - julianday(i.due_date) >= :min_days
               ORDER BY days_overdue DESC""",
        keywords=("atrasad", "inadimpl", "vencid", "overdue", "unpaid", "cobrança", "devendo"),
    ),
    Rule(
        id="customer_orders",
        title="Orders of a customer",
        description="Recent orders of one customer, searched by name.",
        params=CustomerOrders,
        sql="""SELECT c.name AS customer, o.id AS order_id, o.created_at, o.total
               FROM orders o JOIN customers c ON c.id = o.customer_id
               WHERE c.name LIKE '%' || :customer || '%'
               ORDER BY o.created_at DESC LIMIT 20""",
        keywords=("pedidos do", "pedidos da", "orders of", "cliente", "customer", "comprou"),
    ),
]}

RuleId = Literal["sales_total", "top_products", "stock_below", "overdue_invoices", "customer_orders"]
assert set(RuleId.__args__) == set(RULES), "RuleId literal out of sync with RULES"


class RuleCall(BaseModel):
    """Router output: the audited rule to run and its raw, not yet validated params."""
    model_config = ConfigDict(extra="forbid")
    rule_id: RuleId
    params: dict = Field(default_factory=dict)
    routed_by: Literal["llm", "fallback", "direct"] = "direct"

    def validated_params(self) -> Params:
        return RULES[self.rule_id].params.model_validate(self.params)
