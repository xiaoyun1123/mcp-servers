"""Zotero SQLite MCP Server — read-only query access to Zotero database."""
import json
import sqlite3
import asyncio
from mcp.server import Server
from mcp.server.stdio import stdio_server
import mcp.types as types

DB_PATH = r"D:\Zoteroprojects\zotero.sqlite"

server = Server("zotero")


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="zotero_query",
            description="Run a read-only SQL query against the Zotero SQLite database. Returns results as JSON array of objects.",
            inputSchema={
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "SQL SELECT query to execute. Only SELECT statements allowed.",
                    }
                },
                "required": ["sql"],
            },
        ),
        types.Tool(
            name="zotero_tables",
            description="List all tables in the Zotero SQLite database with their column names.",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name == "zotero_tables":
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            tables = cursor.fetchall()
            result = {}
            for (tname,) in tables:
                cursor.execute(f'PRAGMA table_info("{tname}")')
                cols = [f"{row[1]} ({row[2]})" for row in cursor.fetchall()]
                result[tname] = cols
            conn.close()
            return [
                types.TextContent(
                    type="text",
                    text=json.dumps(result, ensure_ascii=False, indent=2),
                )
            ]
        except Exception as e:
            return [types.TextContent(type="text", text=f"Error: {e}")]

    if name == "zotero_query":
        sql = arguments["sql"].strip()
        if not sql.upper().lstrip().startswith("SELECT"):
            return [
                types.TextContent(
                    type="text", text="Error: Only SELECT queries are allowed"
                )
            ]
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(sql)
            rows = cursor.fetchall()
            columns = (
                [desc[0] for desc in cursor.description]
                if cursor.description
                else []
            )
            result = [dict(zip(columns, row)) for row in rows]
            conn.close()
            return [
                types.TextContent(
                    type="text",
                    text=json.dumps(result, ensure_ascii=False, indent=2, default=str),
                )
            ]
        except Exception as e:
            return [types.TextContent(type="text", text=f"Error: {e}")]

    return [types.TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
