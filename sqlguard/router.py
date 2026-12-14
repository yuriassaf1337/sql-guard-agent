"""Natural language -> RuleCall.

1. LLM router: any OpenAI-compatible chat endpoint (Ollama, OpenAI, Groq, LM Studio...).
   The model only sees the rule catalog and must answer with JSON {rule_id, params}.
   Its answer is validated with Pydantic; anything invalid is discarded.
2. Fallback router: deterministic keywords + date/number parsing. Used when no LLM is
   configured, the call fails, or the LLM answer does not validate.
"""
from __future__ import annotations

import calendar
import json
import logging
import os
import re
import unicodedata
from datetime import date

import httpx
from pydantic import ValidationError

from .rules import RULES, RuleCall

log = logging.getLogger("sqlguard.router")

MONTHS = {m: i for i, m in enumerate(
    ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
     "setembro", "outubro", "novembro", "dezembro"], start=1)}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_name) if m})


class NoRuleMatched(ValueError):
    pass


def _norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


# ---------- fallback ----------

def parse_period(q: str, today: date) -> tuple[date, date]:
    n = _norm(q)
    iso = re.findall(r"\d{4}-\d{2}-\d{2}", n)
    if len(iso) >= 2:
        return date.fromisoformat(iso[0]), date.fromisoformat(iso[1])
    for name, m in MONTHS.items():
        hit = re.search(rf"\b{name}\b(?:\s+de)?\s*(\d{{4}})?", n)
        if hit:
            y = int(hit.group(1)) if hit.group(1) else today.year
            return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    if re.search(r"\b(este|esse|neste|nesse|deste|desse) mes\b|\bthis month\b", n):
        return today.replace(day=1), today
    if re.search(r"\b(mes passado|ultimo mes|last month)\b", n):
        y, m = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
        return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    year = re.search(r"\b(20\d{2})\b", n)
    if year:
        y = int(year.group(1))
        return date(y, 1, 1), date(y, 12, 31)
    return date(today.year, 1, 1), today


def _first_int(q: str) -> int | None:
    m = re.search(r"\b(\d{1,4})\b(?!-\d)", re.sub(r"\b20\d{2}\b|\d{4}-\d{2}-\d{2}", " ", q))
    return int(m.group(1)) if m else None


def fallback_route(question: str, today: date | None = None) -> RuleCall:
    today = today or date.today()
    n = _norm(question)
    scores = {rid: sum(1 for k in r.keywords if re.search(r"\b" + re.escape(_norm(k)), n)) for rid, r in RULES.items()}
    # "top/mais vendidos" also matches "vendas": prefer the more specific rule.
    if scores["top_products"]:
        scores["sales_total"] = 0
    rid = max(scores, key=scores.get)
    if scores[rid] == 0:
        raise NoRuleMatched("No audited rule matches this question.")
    num = _first_int(n)
    if rid in ("sales_total", "top_products"):
        start, end = parse_period(question, today)
        params = {"start": start.isoformat(), "end": end.isoformat()}
        if rid == "top_products" and num:
            params["limit"] = min(num, 20)
    elif rid == "stock_below":
        params = {"threshold": num} if num is not None else {}
    elif rid == "overdue_invoices":
        params = {"today": today.isoformat()}
        if num:
            params["min_days"] = num
    else:  # customer_orders
        quoted = re.search(r"[\"“']([^\"”']{2,80})[\"”']", question)
        after = re.search(r"(?:pedidos|compras|orders)\s+(?:do|da|de|of)\s+(?:cliente\s+)?(.+?)[?.!]*$", question, re.I)
        name = (quoted or after)
        if not name:
            raise NoRuleMatched("Which customer? Put the name in quotes.")
        params = {"customer": name.group(1).strip()}
    return RuleCall(rule_id=rid, params=params, routed_by="fallback")


# ---------- LLM ----------

SYSTEM = """You route business questions to an audited SQL rule catalog.
You NEVER write SQL. Reply with ONLY a JSON object: {{"rule_id": "<id>", "params": {{...}}}}
or {{"rule_id": null}} if no rule fits. Dates are YYYY-MM-DD. Today is {today}.
Catalog:
{catalog}"""


class LLMRouter:
    def __init__(self, base_url: str | None = None, model: str | None = None, api_key: str | None = None,
                 timeout: float = 30.0):
        self.base_url = (base_url or os.getenv("SQLGUARD_LLM_BASE_URL") or "").rstrip("/")
        self.model = model or os.getenv("SQLGUARD_LLM_MODEL") or ""
        self.api_key = api_key or os.getenv("SQLGUARD_LLM_API_KEY") or "not-needed"
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.model)

    async def route(self, question: str, today: date | None = None,
                    client: httpx.AsyncClient | None = None) -> RuleCall | None:
        if not self.enabled:
            return None
        today = today or date.today()
        catalog = json.dumps([r.schema_for_prompt() for r in RULES.values()], ensure_ascii=False, default=str)
        body = {"model": self.model, "temperature": 0,
                "messages": [{"role": "system", "content": SYSTEM.format(today=today.isoformat(), catalog=catalog)},
                             {"role": "user", "content": question}]}
        own = client is None
        client = client or httpx.AsyncClient(timeout=self.timeout)
        try:
            r = await client.post(f"{self.base_url}/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {self.api_key}"})
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"]
            data = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
            if not data.get("rule_id"):
                return None
            call = RuleCall(rule_id=data["rule_id"], params=data.get("params") or {}, routed_by="llm")
            call.validated_params()  # reject bad params here so the fallback can try
            return call
        except (httpx.HTTPError, KeyError, AttributeError, json.JSONDecodeError, ValidationError) as e:
            log.warning("LLM routing discarded: %s", e)
            return None
        finally:
            if own:
                await client.aclose()


async def route(question: str, llm: LLMRouter | None = None, today: date | None = None) -> RuleCall:
    llm = llm or LLMRouter()
    call = await llm.route(question, today=today)
    return call or fallback_route(question, today=today)
