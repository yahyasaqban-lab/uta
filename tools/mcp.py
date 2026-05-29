"""Uta — MCP (Model Context Protocol) client.

Connects to MCP servers via stdio transport (JSON-RPC).
Supports tools/list and tools/call.

Usage:
  uta "mcp_add('filesystem', 'npx', '-y', '@modelcontextprotocol/server-filesystem', '/path')"
  uta "mcp_list()"
  uta "mcp_call('read_file', 'path=/tmp/test.txt')"
"""

import json, subprocess, os
from pathlib import Path
from typing import Any

MCP_REQUEST_ID = 0


class MCPServer:
    """Represents a single MCP server connection (stdio transport)."""

    def __init__(self, name: str, command: str, args: list[str], env: dict | None = None):
        self.name = name
        self.command = command
        self.args = args
        self.env = env or {}
        self._proc: subprocess.Popen | None = None
        self._tools: list[dict] = []

    def _ensure_running(self):
        if self._proc and self._proc.poll() is None:
            return
        merged_env = os.environ.copy()
        merged_env.update(self.env)
        self._proc = subprocess.Popen(
            [self.command, *self.args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=merged_env,
            text=True
        )

    def _request(self, method: str, params: dict | None = None) -> dict:
        global MCP_REQUEST_ID
        self._ensure_running()
        MCP_REQUEST_ID += 1
        req = json.dumps({
            "jsonrpc": "2.0",
            "id": MCP_REQUEST_ID,
            "method": method,
            "params": params or {},
        })
        try:
            self._proc.stdin.write(req + "\n")
            self._proc.stdin.flush()
            resp = self._proc.stdout.readline()
            return json.loads(resp)
        except Exception as e:
            return {"error": {"message": str(e)}}

    def list_tools(self) -> list[dict]:
        resp = self._request("tools/list")
        if "error" in resp:
            return []
        self._tools = resp.get("result", {}).get("tools", [])
        return self._tools

    def call_tool(self, name: str, arguments: dict) -> dict:
        resp = self._request("tools/call", {"name": name, "arguments": arguments})
        if "error" in resp:
            return {"error": resp["error"]["message"]}
        return resp.get("result", {})

    def close(self):
        if self._proc:
            self._proc.terminate()
            self._proc = None


class MCPManager:
    """Manages multiple MCP servers and provides a unified tool interface."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._servers: dict[str, MCPServer] = {}
        self._load_servers()

    def _load_servers(self):
        servers_cfg = self.cfg.get("mcp_servers", {})
        for name, srv_conf in servers_cfg.items():
            try:
                self._servers[name] = MCPServer(
                    name=name,
                    command=str(srv_conf.get("command", "")),
                    args=list(srv_conf.get("args", [])),
                    env=srv_conf.get("env"),
                )
            except Exception:
                pass

    def _save_servers(self):
        servers_cfg = {}
        for name, srv in self._servers.items():
            servers_cfg[name] = {
                "command": srv.command,
                "args": srv.args,
                "env": srv.env if srv.env else None,
            }
        self.cfg.set("mcp_servers", servers_cfg)
        self.cfg.save_global()

    # --- Public API ---

    def list_servers(self) -> str:
        """List all configured MCP servers and their tools."""
        if not self._servers:
            return "No MCP servers configured. Use mcp_add to add one."
        lines = []
        for name, srv in self._servers.items():
            try:
                tools = srv.list_tools()
                tool_names = [t.get("name", "?") for t in tools]
                lines.append(f"  {name}: {', '.join(tool_names) if tool_names else '(no tools)'}")
            except Exception as e:
                lines.append(f"  {name}: error — {e}")
        return "\n".join(lines)

    def add_server(self, name: str, command: str, *args: str) -> str:
        """Add a new MCP server. Args after command are passed to the server process.
        Example: mcp_add('fs', 'npx', '-y', '@modelcontextprotocol/server-filesystem', '/tmp')
        """
        if name in self._servers:
            return f"Server '{name}' already exists. Remove it first with mcp_remove."
        try:
            srv = MCPServer(name=name, command=command, args=list(args))
            # Test connection
            tools = srv.list_tools()
            tool_count = len(tools)
            self._servers[name] = srv
            self._save_servers()
            tool_names = [t.get("name", "?") for t in tools]
            return f"✅ Added MCP server '{name}' ({tool_count} tools): {', '.join(tool_names)}"
        except Exception as e:
            return f"Failed to add MCP server: {e}"

    def remove_server(self, name: str) -> str:
        """Remove an MCP server."""
        if name not in self._servers:
            return f"Server '{name}' not found"
        self._servers[name].close()
        del self._servers[name]
        self._save_servers()
        return f"Removed MCP server '{name}'"

    def call_tool(self, server_name: str, tool_name: str, **kwargs) -> str:
        """Call a tool on an MCP server by name.
        Example: mcp_call('fs', 'read_file', path='/tmp/test.txt')
        """
        srv = self._servers.get(server_name)
        if not srv:
            return f"Server '{server_name}' not found. Available: {', '.join(self._servers.keys())}"
        try:
            result = srv.call_tool(tool_name, kwargs)
            if "error" in result:
                return f"MCP tool error: {result['error']}"
            # MCP content is usually a list of content parts
            content = result.get("content", [])
            parts = []
            for c in content:
                if isinstance(c, dict):
                    parts.append(str(c.get("text", str(c))))
                else:
                    parts.append(str(c))
            return "\n".join(parts)[:5000] if parts else str(result)[:5000]
        except Exception as e:
            return f"MCP call error: {e}"

    def get_all_tools(self) -> dict[str, callable]:
        """Return a dict of dynamic MCP tool names -> callables for the agent."""
        tools = {}
        for srv_name, srv in self._servers.items():
            try:
                for t in srv.list_tools():
                    t_name = t.get("name", "")
                    if t_name:
                        # Create a closure that captures the server and tool name
                        def make_callable(sn=srv_name, tn=t_name):
                            def fn(**kwargs):
                                return self.call_tool(sn, tn, **kwargs)
                            fn.__doc__ = f"MCP tool '{tn}' on server '{sn}'"
                            return fn
                        tools[f"{srv_name}_{t_name}"] = make_callable()
            except Exception:
                continue
        return tools
