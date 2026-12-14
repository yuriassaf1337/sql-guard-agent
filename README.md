<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/banner-dark.png">
    <img alt="sql-guard-agent" src="docs/img/banner-light.png" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/yuriassaf1337/sql-guard-agent/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/yuriassaf1337/sql-guard-agent/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-3776ab?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="MCP server" src="https://img.shields.io/badge/MCP-server-6a4ce2">
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-lightgrey">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#guardrails">Guardrails</a> ·
  <a href="#use-it-from-an-agent-mcp">MCP</a> ·
  <a href="#numbers">Numbers</a>
</p>

<br>

Business users ask things like *"quais os 3 produtos mais vendidos em março?"*, and an LLM that writes SQL for them is one prompt injection away from `DROP TABLE`. In this project the model writes no SQL. It reads a catalog of hand-written queries and picks one, then fills in typed parameters. Pydantic checks those parameters before anything reaches the database, and the database connection is read-only.

I built the same pattern for a client portal on top of a legacy ERP. This repository is a small open version with a fake store database, so you can run it in a minute.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/stats-dark.png">
    <img alt="20 tests passing, 16 of 16 eval questions routed correctly, 0 free-form SQL paths, worst p95 of 7 ms" src="docs/img/stats-light.png" width="100%">
  </picture>
</p>

## Quick start

```bash
git clone https://github.com/yuriassaf1337/sql-guard-agent && cd sql-guard-agent
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

pytest -q                                  # 20 tests
uvicorn sqlguard.api:app --reload          # http://127.0.0.1:8000/docs
```

The first request creates `demo.db` with a year of generated orders. Ask it something:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/demo-dark.png">
    <img alt="curl request to /ask and the JSON response with the top 3 products of March 2026" src="docs/img/demo-light.png" width="100%">
  </picture>
</p>

No LLM is needed for that answer. Without one, an offline router handles the question with keywords and date parsing (`"routed_by": "fallback"`). To route with a model, point it at any OpenAI-compatible endpoint:

```bash
# local, with Ollama
export SQLGUARD_LLM_BASE_URL=http://localhost:11434/v1
export SQLGUARD_LLM_MODEL=llama3.1

# or a hosted API
export SQLGUARD_LLM_BASE_URL=https://api.openai.com/v1
export SQLGUARD_LLM_MODEL=gpt-4o-mini
export SQLGUARD_LLM_API_KEY=sk-...
```

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/architecture-dark.png">
    <img alt="Question goes to the LLM router, then the Pydantic gate, the audited rule and a read-only SQLite connection. Rejected or offline routing falls back to a keyword router." src="docs/img/architecture-light.png" width="100%">
  </picture>
</p>

The LLM gets the rule catalog (ids, descriptions, JSON schema of the params) and today's date, and has to answer with `{"rule_id": ..., "params": {...}}`. If the reply is not JSON, names a rule that does not exist, or carries params that fail validation, the router throws it away and the fallback answers. A bad model reply costs you a slightly worse route and nothing else.

| Rule | Answers | Params |
|---|---|---|
| `sales_total` | revenue and order count in a period | `start`, `end` |
| `top_products` | best sellers by units | `start`, `end`, `limit` (1 to 20) |
| `stock_below` | products under a stock threshold | `threshold` |
| `overdue_invoices` | unpaid invoices past due | `min_days`, `today` |
| `customer_orders` | recent orders of one customer | `customer` (2 to 80 chars) |

Adding a rule means writing one `Rule(...)` in [`sqlguard/rules.py`](sqlguard/rules.py) with its SQL and a Pydantic model for the params. Someone reviews that SQL once, in a pull request, instead of reviewing whatever a model produces at runtime.

## Guardrails

Every row below has a test in [`tests/`](tests).

| Attack | What stops it | Test |
|---|---|---|
| Model invents a rule (`"raw_sql"`) | `rule_id` is a closed `Literal` | `test_llm_bad_answers_are_discarded` |
| Extra param such as `{"sql": "DELETE ..."}` | `extra="forbid"` on every params model | `test_extra_params_rejected` |
| `"1; DROP TABLE orders"` as a date | typed `date` fields | `test_bad_types_rejected` |
| `limit: 10000` | bounded ints (`le=20`) | `test_out_of_range_rejected` |
| `x'; DROP TABLE orders; --` as a customer name | bound parameters, so it is only a search string | `test_injection_in_text_param_is_just_data` |
| A rule with a write bug | SQLite opened with `mode=ro` | `test_connection_is_read_only` |
| Model replies with prose or raw SQL | JSON parse fails, fallback answers | `test_llm_bad_answers_are_discarded` |
| Question outside the catalog | `404`, no query runs | `test_ask_unrelated_is_404` |

Each execution is logged with the rule, bound params, router and timing, so you can audit who asked for what.

## Use it from an agent (MCP)

`python -m sqlguard.mcp_server` starts an MCP server over stdio with three tools: `list_rules`, `run_rule` and `ask`. Claude Desktop config:

```json
{
  "mcpServers": {
    "sql-guard": {
      "command": "python",
      "args": ["-m", "sqlguard.mcp_server"],
      "cwd": "/path/to/sql-guard-agent"
    }
  }
}
```

The agent sees the catalog and can run rules. It has no tool that accepts SQL.

## Numbers

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/latency-dark.png">
    <img alt="Bar chart of p50 and p95 latency per rule; all rules under 3 ms at p50, top_products is the slowest at about 7 ms p95" src="docs/img/latency-light.png" width="100%">
  </picture>
</p>

`top_products` is the slowest because it joins orders, items and products over a full year. The figures come from [`scripts/bench.py`](scripts/bench.py) on a 4-core desktop. Run it yourself, and then `python scripts/figures.py` to redraw the charts.

The router eval lives in [`tests/test_router.py`](tests/test_router.py): 16 questions in Portuguese and English, each with the rule and params it should produce. The offline router gets all 16 right, and CI fails if accuracy drops under 90%.

## Layout

```
sqlguard/
  rules.py        rule catalog and param models
  router.py       LLM router + offline fallback
  engine.py       read-only execution and audit log
  api.py          FastAPI app
  mcp_server.py   MCP tools
  db.py           demo database (fixed seed, fictional data)
tests/            guardrails, router eval, API and MCP
scripts/          benchmark and README figures
```

## License

MIT
