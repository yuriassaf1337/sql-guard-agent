"""MCP server (stdio). Lets an agent (Claude Desktop, Cursor, etc.) query the database
through audited rules only. Run: python -m sqlguard.mcp_server"""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from pydantic import ValidationError

from .api import get_engine
from .router import NoRuleMatched, route
from .rules import RULES, RuleCall

mcp = MCPServer("sql-guard")


@mcp.tool()
def list_rules() -> list[dict]:
    """List the audited SQL rules and their parameters. There is no way to run free SQL."""
    return [r.schema_for_prompt() | {"title": r.title} for r in RULES.values()]


@mcp.tool()
async def run_rule(rule_id: str, params: dict | None = None) -> dict:
    """Run one audited rule with typed parameters (see list_rules)."""
    try:
        res = await get_engine().run(RuleCall(rule_id=rule_id, params=params or {}, routed_by="direct"))
        return res.model_dump()
    except ValidationError as e:
        return {"error": "invalid parameters", "details": e.errors(include_url=False, include_context=False)}


@mcp.tool()
async def ask(question: str) -> dict:
    """Answer a business question in natural language by routing it to one audited rule."""
    try:
        return (await get_engine().run(await route(question))).model_dump()
    except (NoRuleMatched, ValidationError) as e:
        return {"error": str(e)}


if __name__ == "__main__":
    mcp.run()
