"""Stata MCP Server — run .do scripts via StataMP-64 in batch mode."""
import os
import tempfile
import subprocess
import asyncio
from pathlib import Path
from mcp.server import Server
from mcp.server.stdio import stdio_server
import mcp.types as types

STATA_EXE = r"D:\Program Files\Stata18\StataMP-64.exe"

server = Server("stata")


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="stata_run",
            description="Execute a Stata .do script in batch mode and return the log output. The script runs in a temporary directory; use full paths when referencing data files. Commands like save/replace/drop that modify data will be flagged for confirmation.",
            inputSchema={
                "type": "object",
                "properties": {
                    "script": {
                        "type": "string",
                        "description": "Stata .do script content. Use full paths for data files.",
                    }
                },
                "required": ["script"],
            },
        ),
        types.Tool(
            name="stata_describe",
            description="Return variable names, types, and summary stats for a .dta file using Stata's describe and summarize commands.",
            inputSchema={
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "Full path to the .dta file.",
                    }
                },
                "required": ["filepath"],
            },
        ),
    ]


def _detect_destructive(script: str) -> list[str]:
    """Return list of destructive commands found in the script."""
    destructive = []
    # Commands that modify data on disk
    patterns = {
        "save": r"\bsave\b",
        "replace": r"\breplace\b",
        "drop": r"\bdrop\b",
        "erase": r"\berase\b",
        "rm": r"\brm\b",
        "shell": r"\bshell\b",
        "outsheet": r"\boutsheet\b",
        "outreg2": r"\boutreg2\b",
    }
    import re
    for cmd, pat in patterns.items():
        if re.search(pat, script, re.IGNORECASE):
            destructive.append(cmd)
    return destructive


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name == "stata_describe":
        filepath = arguments["filepath"]
        script = f'''use "{filepath}", clear
describe
summarize
'''
        # Reuse stata_run logic by recursing internally
        return await _run_stata(script)

    if name == "stata_run":
        script = arguments["script"]
        destructive = _detect_destructive(script)
        warning = ""
        if destructive:
            warning = (
                f"WARNING: Script contains potentially destructive commands: {', '.join(destructive)}. "
                "These may modify data files on disk.\n\n"
            )
        results = await _run_stata(script)
        if warning:
            results[0] = types.TextContent(
                type="text", text=warning + results[0].text
            )
        return results

    return [types.TextContent(type="text", text=f"Unknown tool: {name}")]


async def _run_stata(script: str) -> list[types.TextContent]:
    # Use D: drive temp to avoid C: permission issues with Stata's auto-log
    import os as _os
    _os.makedirs("D:/temp/stata_mcp", exist_ok=True)
    work_dir = Path(tempfile.mkdtemp(prefix="smcp_", dir="D:/temp/stata_mcp"))
    do_file = work_dir / "script.do"

    # No manual log using — Stata /e batch mode auto-creates script.log
    do_content = f"clear\r\nset more off\r\n{script}\r\nexit, clear\r\n"
    do_file.write_text(do_content)

    try:
        result = subprocess.run(
            [STATA_EXE, "/e", "do", "script.do"],
            capture_output=True,
            text=True,
            timeout=300,
            cwd=str(work_dir),
        )

        log_content = ""
        auto_log = work_dir / "script.log"
        if auto_log.exists():
            log_content = auto_log.read_text(encoding="utf-8", errors="replace")

        # Trim Stata banner (everything before ". do script.do")
        trimmed_log = log_content
        marker = ". do script.do"
        if marker in log_content:
            idx = log_content.index(marker)
            trimmed_log = log_content[idx:]

        output_parts = [f"Return code: {result.returncode}"]
        if result.stderr:
            output_parts.append(f"Stderr:\n{result.stderr}")
        output_parts.append(f"Log:\n{trimmed_log}")
        output = "\n\n".join(output_parts)

        return [types.TextContent(type="text", text=output)]
    except subprocess.TimeoutExpired:
        return [
            types.TextContent(
                type="text", text="Error: Stata execution timed out (5 minutes)"
            )
        ]
    except Exception as e:
        return [types.TextContent(type="text", text=f"Error running Stata: {e}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
