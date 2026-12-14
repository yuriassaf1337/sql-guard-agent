import json

import httpx
import pytest

from sqlguard.router import LLMRouter, NoRuleMatched, fallback_route, route

from .conftest import TODAY

# Small eval set: question -> expected rule (and key params). Accuracy is asserted below.
EVAL = [
    ("Quanto faturamos em março de 2026?", "sales_total", {"start": "2026-03-01", "end": "2026-03-31"}),
    ("Qual foi a receita de 2026-02-01 a 2026-02-15?", "sales_total", {"start": "2026-02-01", "end": "2026-02-15"}),
    ("Vendas deste mês", "sales_total", {"start": "2026-12-01", "end": "2026-12-14"}),
    ("Total de vendas do mês passado", "sales_total", {"start": "2026-11-01", "end": "2026-11-30"}),
    ("Quais os 3 produtos mais vendidos em junho?", "top_products", {"limit": 3, "start": "2026-06-01"}),
    ("Top produtos de 2026", "top_products", {"start": "2026-01-01", "end": "2026-12-31"}),
    ("Ranking dos campeões de venda em outubro de 2026", "top_products", {"start": "2026-10-01"}),
    ("Quais produtos estão com estoque abaixo de 15?", "stock_below", {"threshold": 15}),
    ("O que está acabando no estoque?", "stock_below", {}),
    ("Quem está inadimplente há mais de 30 dias?", "overdue_invoices", {"min_days": 30}),
    ("Faturas vencidas e não pagas", "overdue_invoices", {}),
    ("Clientes devendo pra gente", "overdue_invoices", {}),
    ("Pedidos do cliente \"Café Central\"", "customer_orders", {"customer": "Café Central"}),
    ("Mostre os pedidos da Padaria Sol Nascente", "customer_orders", {"customer": "Padaria Sol Nascente"}),
    ("What were sales in April 2026?", "sales_total", {"start": "2026-04-01", "end": "2026-04-30"}),
    ("Show overdue invoices", "overdue_invoices", {}),
]


def test_fallback_eval_accuracy():
    ok = 0
    for q, rule, params in EVAL:
        try:
            call = fallback_route(q, today=TODAY)
        except NoRuleMatched:
            print("MISS (no rule):", q)
            continue
        if call.rule_id == rule and all(call.params.get(k) == v for k, v in params.items()):
            ok += 1
        else:
            print("MISS:", q, "->", call.rule_id, call.params)
        call.validated_params()
    acc = ok / len(EVAL)
    print(f"fallback accuracy: {ok}/{len(EVAL)} = {acc:.0%}")
    assert acc >= 0.9


def test_unrelated_question_has_no_rule():
    with pytest.raises(NoRuleMatched):
        fallback_route("Qual a capital da França?", today=TODAY)


def _mock_llm(content: str):
    def handler(request: httpx.Request):
        body = json.loads(request.content)
        assert "NEVER write SQL" in body["messages"][0]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_llm_valid_answer_is_used():
    llm = LLMRouter(base_url="http://llm", model="m")
    call = await llm.route("estoque baixo", today=TODAY,
                           client=_mock_llm('{"rule_id": "stock_below", "params": {"threshold": 7}}'))
    assert call.rule_id == "stock_below" and call.routed_by == "llm"


@pytest.mark.asyncio
@pytest.mark.parametrize("content", [
    '{"rule_id": "raw_sql", "params": {"sql": "DROP TABLE orders"}}',   # not in catalog
    '{"rule_id": "stock_below", "params": {"threshold": -1}}',          # out of range
    'Sure! SELECT * FROM customers',                                    # not JSON
])
async def test_llm_bad_answers_are_discarded(content):
    llm = LLMRouter(base_url="http://llm", model="m")
    assert await llm.route("x", today=TODAY, client=_mock_llm(content)) is None


@pytest.mark.asyncio
async def test_route_falls_back_when_llm_disabled():
    call = await route("estoque abaixo de 5", llm=LLMRouter(base_url="", model=""), today=TODAY)
    assert call.routed_by == "fallback" and call.params == {"threshold": 5}
