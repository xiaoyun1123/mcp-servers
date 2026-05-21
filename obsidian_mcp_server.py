"""Obsidian MCP Server — structured access to Obsidian vault for Claudian."""
import json
import asyncio
import re
import os
from pathlib import Path
from mcp.server import Server
from mcp.server.stdio import stdio_server
import mcp.types as types

VAULT_ROOT = Path("D:/MyVault")

server = Server("obsidian")


def _vault_path(rel: str) -> Path:
    """Resolve a vault-relative path, blocking traversal attempts."""
    p = (VAULT_ROOT / rel).resolve()
    if not str(p).startswith(str(VAULT_ROOT.resolve())):
        raise ValueError(f"Path traversal blocked: {rel}")
    return p


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="obsidian_search",
            description="Full-text search across the Obsidian vault. Returns matching file paths and line content.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search term or regex pattern."},
                    "directory": {"type": "string", "description": "Optional subdirectory to limit search (e.g. Atlas/Concepts/)."},
                    "max_results": {"type": "integer", "description": "Max results (default 20)."},
                },
                "required": ["query"],
            },
        ),
        types.Tool(
            name="obsidian_read",
            description="Read a markdown file from the vault. Returns full content.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Vault-relative path to the markdown file (e.g. Atlas/Concepts/LLM-Wiki.md)."},
                },
                "required": ["path"],
            },
        ),
        types.Tool(
            name="obsidian_write",
            description="Write/update a markdown file in the vault.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Vault-relative path (e.g. Atlas/Concepts/NewConcept.md)."},
                    "content": {"type": "string", "description": "Full markdown content to write."},
                },
                "required": ["path", "content"],
            },
        ),
        types.Tool(
            name="obsidian_list",
            description="List directory contents in the vault.",
            inputSchema={
                "type": "object",
                "properties": {
                    "directory": {"type": "string", "description": "Vault-relative directory path (default: vault root)."},
                    "pattern": {"type": "string", "description": "Optional glob pattern filter (e.g. *.md)."},
                },
                "required": [],
            },
        ),
        types.Tool(
            name="obsidian_get_structure",
            description="Get the vault directory tree structure (directories and markdown files).",
            inputSchema={
                "type": "object",
                "properties": {
                    "root": {"type": "string", "description": "Optional subdirectory to start from (default: vault root)."},
                },
                "required": [],
            },
        ),
        types.Tool(
            name="obsidian_get_links",
            description="Extract all [[wikilinks]] from a markdown file.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Vault-relative path to the markdown file."},
                },
                "required": ["path"],
            },
        ),
        types.Tool(
            name="obsidian_get_backlinks",
            description="Find all files that contain a wikilink to the given path.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Vault-relative path to find backlinks for (e.g. Atlas/Concepts/LLM-Wiki.md)."},
                },
                "required": ["path"],
            },
        ),
        types.Tool(
            name="obsidian_check_links",
            description="Check which [[wikilinks]] in a file are broken (target doesn't exist).",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Vault-relative path to the file to check."},
                },
                "required": ["path"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name == "obsidian_search":
        q = arguments["query"]
        subdir = arguments.get("directory", "")
        max_results = arguments.get("max_results", 20)
        search_root = _vault_path(subdir) if subdir else VAULT_ROOT
        results = []
        for md in search_root.rglob("*.md"):
            try:
                text = md.read_text(encoding="utf-8")
            except Exception:
                continue
            for i, line in enumerate(text.split("\n"), 1):
                if q.lower() in line.lower():
                    rel = str(md.relative_to(VAULT_ROOT))
                    results.append({"file": rel, "line": i, "text": line.strip()[:200]})
                    if len(results) >= max_results:
                        break
            if len(results) >= max_results:
                break
        return [types.TextContent(type="text", text=json.dumps(results, ensure_ascii=False, indent=2))]

    if name == "obsidian_read":
        p = _vault_path(arguments["path"])
        if not p.exists():
            return [types.TextContent(type="text", text=f"File not found: {arguments['path']}")]
        content = p.read_text(encoding="utf-8")
        return [types.TextContent(type="text", text=content)]

    if name == "obsidian_write":
        p = _vault_path(arguments["path"])
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(arguments["content"], encoding="utf-8")
        return [types.TextContent(type="text", text=f"Written: {arguments['path']}")]

    if name == "obsidian_list":
        subdir = arguments.get("directory", "")
        pattern = arguments.get("pattern", "*.md")
        target = _vault_path(subdir) if subdir else VAULT_ROOT
        files = sorted([
            str(f.relative_to(VAULT_ROOT))
            for f in target.glob(pattern)
        ])
        return [types.TextContent(type="text", text=json.dumps(files, ensure_ascii=False, indent=2))]

    if name == "obsidian_get_structure":
        root = arguments.get("root", "")
        start = _vault_path(root) if root else VAULT_ROOT

        def tree(d: Path, prefix: str = "") -> list[str]:
            lines = []
            entries = sorted(d.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
            for e in entries:
                if e.name.startswith(".") or e.name.startswith("_"):
                    continue
                if e.is_dir():
                    lines.append(f"{prefix}├── {e.name}/")
                    lines.extend(tree(e, prefix + "│   "))
                elif e.suffix == ".md":
                    lines.append(f"{prefix}├── {e.name}")
            return lines

        lines = [str(start.relative_to(VAULT_ROOT)) if start != VAULT_ROOT else "Vault"] + tree(start)
        return [types.TextContent(type="text", text="\n".join(lines))]

    if name == "obsidian_get_links":
        p = _vault_path(arguments["path"])
        if not p.exists():
            return [types.TextContent(type="text", text=f"File not found: {arguments['path']}")]
        content = p.read_text(encoding="utf-8")
        links = re.findall(r"\[\[([^\]|#]+)(?:[|#][^\]]+)?\]\]", content)
        uniq = list(dict.fromkeys(links))
        return [types.TextContent(type="text", text=json.dumps(uniq, ensure_ascii=False, indent=2))]

    if name == "obsidian_get_backlinks":
        target = arguments["path"]
        backlinks = []
        for md in VAULT_ROOT.rglob("*.md"):
            try:
                content = md.read_text(encoding="utf-8")
            except Exception:
                continue
            if f"[[{target}" in content or f"[[{target}|" in content or f"[[{target}#" in content:
                backlinks.append(str(md.relative_to(VAULT_ROOT)))
        return [types.TextContent(type="text", text=json.dumps(backlinks, ensure_ascii=False, indent=2))]

    if name == "obsidian_check_links":
        p = _vault_path(arguments["path"])
        if not p.exists():
            return [types.TextContent(type="text", text=f"File not found: {arguments['path']}")]
        content = p.read_text(encoding="utf-8")
        links = re.findall(r"\[\[([^\]|#]+)(?:[|#][^\]]+)?\]\]", content)
        broken = []
        valid = []
        for link in set(links):
            candidates = [
                _vault_path(link),
                _vault_path(link + ".md"),
                _vault_path(p.parent.name + "/" + link),
                _vault_path(p.parent.name + "/" + link + ".md"),
            ]
            found = any(c.exists() for c in candidates)
            if found:
                valid.append(link)
            else:
                broken.append(link)
        result = {"total": len(set(links)), "valid": len(valid), "broken": len(broken), "broken_links": broken}
        return [types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

    return [types.TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
