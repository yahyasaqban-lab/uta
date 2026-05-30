"""Uta — Tool Registry + MCP Bridge"""

from .files import FileTools
from .git import GitTools
from .web import WebTools
from .mcp import MCPManager


class ToolRegistry:
    """Central registry that collects all built-in tools + MCP tools."""

    def __init__(self, cwd, perm, cfg):
        self.cfg = cfg
        self.file_tools = FileTools(cwd, perm, cfg)
        self.git_tools = GitTools(cwd, perm)
        self.web_tools = WebTools()
        self.mcp = MCPManager(cfg)
        self._mcp_tools_loaded = False

    def get_tool_map(self):
        """Return dict of name -> callable for all tools."""
        tm = {
            # File ops
            "read": self.file_tools.read,
            "write": self.file_tools.write,
            "edit": self.file_tools.edit,
            "grep": self.file_tools.grep,
            "glob": self.file_tools.glob,
            # Git
            "git_status": self.git_tools.status,
            "git_diff": self.git_tools.diff,
            "git_log": self.git_tools.log,
            "git_commit": self.git_tools.commit,
            "git_push_pr": self.git_tools.push_pr,
            # Web
            "web_search": self.web_tools.search,
            "web_fetch": self.web_tools.fetch,
            # MCP
            "mcp_list": self.mcp.list_servers,
            "mcp_add": self.mcp.add_server,
            "mcp_remove": self.mcp.remove_server,
            "mcp_call": self.mcp.call_tool,
            # LSP
            "lsp_diagnostics": self.lsp_diagnostics,
            # Schedule
            "schedule_add": self.schedule_add,
            "schedule_list": self.schedule_list,
            "schedule_remove": self.schedule_remove,
        }
        # Merge MCP dynamic tools if loaded
        if not self._mcp_tools_loaded:
            try:
                mcp_tools = self.mcp.get_all_tools()
                for name, fn in mcp_tools.items():
                    tm[f"mcp_{name}"] = fn
                self._mcp_tools_loaded = True
            except Exception:
                pass
        return tm

    def list_tools(self) -> str:
        tm = self.get_tool_map()
        lines = []
        for name in sorted(tm.keys()):
            fn = tm[name]
            desc = getattr(fn, "__doc__", "") or ""
            lines.append(f"  {name} — {desc.split(chr(10))[0] if desc else '(no desc)'}")
        return "\n".join(lines)

    # Placeholders for LSP & Schedule (implemented inline)
    def lsp_diagnostics(self, path: str = ".") -> str:
        try:
            from .lsp import LSPClient
            c = LSPClient(self.cfg)
            return c.diagnostics(path)
        except Exception as e:
            return f"LSP error: {e}"

    def schedule_add(self, name: str, cron_expr: str, task: str) -> str:
        try:
            from .schedule import Scheduler
            s = Scheduler(self.cfg)
            return s.add(name, cron_expr, task)
        except Exception as e:
            return f"Schedule error: {e}"

    def schedule_list(self) -> str:
        try:
            from .schedule import Scheduler
            s = Scheduler(self.cfg)
            return s.list_jobs()
        except Exception as e:
            return f"Schedule error: {e}"

    def schedule_remove(self, name: str) -> str:
        try:
            from .schedule import Scheduler
            s = Scheduler(self.cfg)
            return s.remove(name)
        except Exception as e:
            return f"Schedule error: {e}"
