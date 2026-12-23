"""Offer the store database to other AI tools through MCP (Model Context Protocol).

    python mcp_server.py      talks to an MCP client over stdin and stdout

A client gets the same protection as the app: the SQL checker, the read-only
database user and hidden IDs.
"""
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app.context import build_context
from app.db import run_query
from app.guardrails import mask_ids, mask_text
from app.tools import frame_to_text

server = MCPServer("rootcause", instructions="Read-only access to the Olist store database.")


@server.tool()
def search_schema(question: str) -> str:
    """Tables, business definitions and example queries that help answer a question."""
    return build_context(question)


@server.tool()
def run_sql(sql: str) -> str:
    """Run one read-only PostgreSQL SELECT on the store tables and return the rows."""
    try:
        _, rows = run_query(sql)  # refuses anything unsafe
    except Exception as error:  # a ToolError's message reaches the client, so it can fix its SQL
        raise ToolError(mask_text(str(error))) from None
    return frame_to_text(mask_ids(rows))


if __name__ == "__main__":
    server.run()
