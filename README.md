# sql-guard-agent

Ask business questions in plain language ("Quais os 3 produtos mais vendidos em março?") and get answers from a database. **No SQL from users or from the model is ever executed.** Every question is routed to an **audited SQL rule** with typed, validated parameters.

It is a small, open version of the approach I use in a client portal over a legacy ERP.

```
question ──► LLM router (any OpenAI-compatible API: Ollama, OpenAI, Groq…)
               │  only sees the rule catalog, must answer JSON {rule_id, params}
               ▼
         Pydantic validation ──✗──► deterministic fallback router (keywords + date parsing)
               ▼
         audited SQL rule ──► read-only connection (mode=ro) ──► rows + audit log
```

Exposed in two ways:
- **HTTP API** (FastAPI): `GET /rules`, `POST /rules/{id}`, `POST /ask`
- **MCP server**, so an agent (Claude Desktop, Cursor…) can use it: tools `list_rules`, `run_rule`, `ask`

## Guardrails (all tested)
- The model picks a `rule_id` from a closed `Literal`. Unknown rules are rejected.
- Params use `extra="forbid"`, typed dates and bounded ints. Injection strings are bound as data, never concatenated.
- The SQLite connection is opened **read-only**, so even a buggy rule cannot write.
- Bad LLM output (not JSON, an unknown rule, out-of-range params) is discarded, and the fallback answers instead.
- Every execution is logged with its rule, params, router and timing.

## Eval
`tests/test_router.py` holds 16 questions in Portuguese and English, each with the rule and params it should map to. The offline fallback router scores **16/16**, and the suite fails if accuracy drops below 90%.

## Run
```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest -q                                            # 20 tests

uvicorn sqlguard.api:app --reload                    # http://127.0.0.1:8000/docs (creates demo.db)
python -m sqlguard.mcp_server                        # MCP over stdio
```

Optional LLM routing (works without it):
```bash
# local Ollama
export SQLGUARD_LLM_BASE_URL=http://localhost:11434/v1 SQLGUARD_LLM_MODEL=llama3.1
# or any OpenAI-compatible API
export SQLGUARD_LLM_BASE_URL=https://api.openai.com/v1 SQLGUARD_LLM_MODEL=gpt-4o-mini SQLGUARD_LLM_API_KEY=...
```

Claude Desktop config:
```json
{ "mcpServers": { "sql-guard": { "command": "python", "args": ["-m", "sqlguard.mcp_server"], "cwd": "/path/to/sql-guard-agent" } } }
```

## Stack
Python 3.12+, FastAPI, Pydantic v2, httpx (async), MCP Python SDK, SQLite, pytest, GitHub Actions.

The demo data is fictional and generated with a fixed seed (`sqlguard/db.py`).
