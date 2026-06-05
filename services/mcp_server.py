"""
Uta v7 — MCP Server & Client

Built-in Model Context Protocol server + client.
Host tools, discover services, JSON-RPC 2.0.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional, Callable


class MCPTool:
    """A registered MCP tool."""

    def __init__(self, name: str, description: str,
                 handler: Callable, parameters: Optional[dict] = None):
        self.name = name
        self.description = description
        self.handler = handler
        self.parameters = parameters or {}

    def to_schema(self) -> dict:
        """Convert to JSON-RPC tool schema."""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.parameters or {
                "type": "object",
                "properties": {}
            }
        }


class MCPRequest:
    """A JSON-RPC 2.0 request."""

    def __init__(self, method: str, params: Optional[dict] = None,
                 request_id: Optional[int] = None):
        self.method = method
        self.params = params or {}
        self.id = request_id

    def to_dict(self) -> dict:
        return {
            "jsonrpc": "2.0",
            "method": self.method,
            "params": self.params,
            "id": self.id,
        }


class MCPResponse:
    """A JSON-RPC 2.0 response."""

    def __init__(self, result: Any = None,
                 error: Optional[dict] = None,
                 request_id: Optional[int] = None):
        self.result = result
        self.error = error
        self.id = request_id

    def to_dict(self) -> dict:
        d = {"jsonrpc": "2.0", "id": self.id}
        if self.error:
            d["error"] = self.error
        else:
            d["result"] = self.result
        return d


class MCPServer:
    """Built-in MCP server for Uta.

    Provides tools like:
    - filesystem read/write
    - git operations
    - search
    - terminal
    """

    def __init__(self):
        self.tools: dict[str, MCPTool] = {}
        self._request_id = 0
        self._register_default_tools()

    def _register_default_tools(self):
        """Register the default built-in tools."""
        self.register_tool(MCPTool(
            "read_file",
            "Read a file from the filesystem",
            self._tool_read_file,
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path"},
                },
                "required": ["path"]
            }
        ))
        self.register_tool(MCPTool(
            "write_file",
            "Write content to a file",
            self._tool_write_file,
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path"},
                    "content": {"type": "string", "description": "Content to write"},
                },
                "required": ["path", "content"]
            }
        ))
        self.register_tool(MCPTool(
            "list_files",
            "List files in a directory",
            self._tool_list_files,
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path"},
                    "pattern": {"type": "string", "description": "Glob pattern (optional)"},
                },
                "required": ["path"]
            }
        ))
        self.register_tool(MCPTool(
            "search_code",
            "Search for text in the codebase",
            self._tool_search_code,
            {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Search pattern"},
                    "path": {"type": "string", "description": "Root path"},
                },
                "required": ["pattern"]
            }
        ))
        self.register_tool(MCPTool(
            "git_status",
            "Get git repository status",
            self._tool_git_status,
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Repo path"},
                },
                "required": ["path"]
            }
        ))
        self.register_tool(MCPTool(
            "run_terminal",
            "Run a shell command",
            self._tool_run_terminal,
            {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Command to run"},
                    "timeout": {"type": "number", "description": "Timeout in seconds"},
                },
                "required": ["command"]
            }
        ))

    def register_tool(self, tool: MCPTool):
        """Register a new tool."""
        self.tools[tool.name] = tool

    def get_tools_schema(self) -> list[dict]:
        """Get tools list (for LLM function calling)."""
        return [t.to_schema() for t in self.tools.values()]

    def handle_request(self, request: dict) -> dict:
        """Process a JSON-RPC 2.0 request."""
        method = request.get("method", "")
        params = request.get("params", {})
        req_id = request.get("id")

        if method == "tools/list":
            return MCPResponse(
                result={"tools": self.get_tools_schema()},
                request_id=req_id
            ).to_dict()

        elif method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments", {})
            if tool_name in self.tools:
                try:
                    result = self.tools[tool_name].handler(**tool_args)
                    return MCPResponse(
                        result=result,
                        request_id=req_id
                    ).to_dict()
                except Exception as e:
                    return MCPResponse(
                        error={"code": -1, "message": str(e)},
                        request_id=req_id
                    ).to_dict()
            else:
                return MCPResponse(
                    error={"code": -32601, "message": f"Tool not found: {tool_name}"},
                    request_id=req_id
                ).to_dict()

        elif method == "ping":
            return MCPResponse(
                result="pong",
                request_id=req_id
            ).to_dict()

        return MCPResponse(
            error={"code": -32601, "message": f"Unknown method: {method}"},
            request_id=req_id
        ).to_dict()

    # ── Tool Handlers ──

    def _tool_read_file(self, path: str) -> str:
        p = Path(path).expanduser().resolve()
        if not p.exists():
            return f"File not found: {path}"
        if p.is_file():
            return p.read_text(encoding='utf-8', errors='replace')
        return "Not a file"

    def _tool_write_file(self, path: str, content: str) -> str:
        p = Path(path).expanduser().resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return f"Written: {path} ({len(content)} bytes)"

    def _tool_list_files(self, path: str, pattern: str = "") -> list[str]:
        p = Path(path).expanduser().resolve()
        if not p.is_dir():
            return [f"Not a directory: {path}"]
        if pattern:
            return [str(f.relative_to(p)) for f in p.rglob(pattern)][:100]
        return [f.name for f in p.iterdir()]

    def _tool_search_code(self, pattern: str, path: str = ".") -> list[str]:
        p = Path(path).expanduser().resolve()
        results = []
        for f in p.rglob("*.py"):
            try:
                for i, line in enumerate(f.read_text().splitlines(), 1):
                    if pattern in line:
                        results.append(f"{f.relative_to(p)}:{i}: {line.strip()}")
                        if len(results) >= 50:
                            return results
            except Exception:
                continue
        return results

    def _tool_git_status(self, path: str) -> str:
        try:
            result = subprocess.run(
                ["git", "status", "--short"],
                cwd=Path(path).expanduser(),
                capture_output=True, text=True, timeout=10
            )
            return result.stdout or "Clean working tree"
        except Exception as e:
            return f"Git error: {e}"

    def _tool_run_terminal(self, command: str, timeout: int = 30) -> str:
        try:
            result = subprocess.run(
                command, shell=True,
                capture_output=True, text=True, timeout=timeout
            )
            output = result.stdout
            if result.stderr:
                output += "\nSTDERR:\n" + result.stderr
            return output
        except subprocess.TimeoutExpired:
            return f"Command timed out ({timeout}s)"
        except Exception as e:
            return f"Error: {e}"


class MCPClient:
    """MCP client for connecting to external MCP servers."""

    def __init__(self):
        self._connections: dict[str, subprocess.Popen] = {}

    def connect_stdio(self, name: str, command: list[str],
                      cwd: str = "") -> bool:
        """Connect to an MCP server via stdio transport."""
        try:
            proc = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd or None,
                text=True,
            )
            self._connections[name] = proc
            return True
        except Exception as e:
            print(f"MCP connect error: {e}")
            return False

    def send_request(self, server_name: str,
                     method: str,
                     params: Optional[dict] = None) -> Optional[dict]:
        """Send a JSON-RPC request to a connected server."""
        proc = self._connections.get(server_name)
        if not proc or not proc.stdin:
            return None

        request = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
            "id": 1,
        }

        try:
            proc.stdin.write(json.dumps(request) + "\n")
            proc.stdin.flush()
            response = proc.stdout.readline() if proc.stdout else ""
            return json.loads(response) if response else None
        except Exception as e:
            return {"error": str(e)}

    def disconnect(self, name: str):
        """Disconnect from a server."""
        proc = self._connections.pop(name, None)
        if proc:
            proc.terminate()
            proc.wait(timeout=5)

    def disconnect_all(self):
        """Disconnect from all servers."""
        for name in list(self._connections.keys()):
            self.disconnect(name)


# Tests
if __name__ == "__main__":
    import tempfile

    server = MCPServer()
    assert len(server.tools) >= 6  # Default tools

    # Test tools/list
    resp = server.handle_request({"method": "tools/list", "id": 1})
    assert "result" in resp
    assert len(resp["result"]["tools"]) >= 6

    # Test read_file
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        f.write("hello world")
        tmp = f.name

    resp = server.handle_request({
        "method": "tools/call",
        "params": {"name": "read_file", "arguments": {"path": tmp}},
        "id": 2
    })
    assert resp["result"] == "hello world"
    os.unlink(tmp)

    # Test ping
    resp = server.handle_request({"method": "ping", "id": 3})
    assert resp["result"] == "pong"

    # Test unknown tool
    resp = server.handle_request({
        "method": "tools/call",
        "params": {"name": "nonexistent", "arguments": {}},
        "id": 4
    })
    assert "error" in resp

    # Test write_file
    with tempfile.TemporaryDirectory() as tmp_dir:
        test_path = Path(tmp_dir) / "test.txt"
        resp = server.handle_request({
            "method": "tools/call",
            "params": {"name": "write_file", "arguments": {
                "path": str(test_path), "content": "written!"
            }},
            "id": 5
        })
        assert "Written" in resp["result"]
        assert test_path.read_text() == "written!"

    # Test client
    client = MCPClient()
    assert client.send_request("nonexistent", "ping") is None

    print("✅ mcp_server.py all tests passed!")
