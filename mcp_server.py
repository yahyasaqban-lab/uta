#!/usr/bin/env python3
"""Uta MCP Server (stdio JSON-RPC 2.0)

Exposes Uta's ToolRegistry (read, write, edit, grep, glob, bash, git_*, web_*, lsp_diagnostics)
as a standard Model Context Protocol server for Claude Desktop, Cursor, or Antigravity.

Usage:
  python3 mcp_server.py [--cwd /path/to/workspace] [--mode allow|ask|deny]
  uta --mcp
"""

import argparse
import json
import sys
from pathlib import Path

UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from config import Config
from core import Permission
from tools import ToolRegistry


def serve_mcp(cwd: Path, mode: str = "allow"):
    cfg = Config(cwd)
    # In stdio MCP mode, stdin is reserved for JSON-RPC frames — never block on input()
    perm = Permission(on_approve=lambda cmd, lvl: mode == "allow" or lvl == "safe")
    perm.mode = mode
    registry = ToolRegistry(cwd, perm, cfg)

    def send(obj: dict):
        sys.stdout.write(json.dumps(obj) + "\n")
        sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params", {}) or {}

        if method == "initialize":
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "uta-mcp", "version": "7.1.0"},
                },
            })
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            tools = []
            for s in registry.get_openai_tools():
                fn = s["function"]
                tools.append({
                    "name": fn["name"],
                    "description": fn["description"],
                    "inputSchema": fn["parameters"],
                })
            send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}})
        elif method == "tools/call":
            name = params.get("name", "")
            args = params.get("arguments", {}) or {}
            tmap = registry.get_tool_map()
            fn = tmap.get(name)
            if not fn:
                send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
                        "isError": True,
                    },
                })
                continue
            try:
                out = fn(**args) if isinstance(args, dict) else fn()
                send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"content": [{"type": "text", "text": str(out)}]},
                })
            except Exception as e:
                send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Tool error: {e}"}],
                        "isError": True,
                    },
                })
        elif req_id is not None:
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            })


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Uta MCP Server")
    p.add_argument("--cwd", default=".", help="Workspace directory")
    p.add_argument("--mode", default="allow", choices=["allow", "ask", "deny"])
    a = p.parse_args()
    serve_mcp(Path(a.cwd).resolve(), mode=a.mode)
