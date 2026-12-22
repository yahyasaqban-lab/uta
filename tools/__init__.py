"""Uta — Tool Registry + MCP Bridge"""

import inspect
import subprocess
from pathlib import Path

from .files import FileTools
from .git import GitTools
from .web import WebTools
from .mcp import MCPManager
from .skills import SkillTools


class ToolRegistry:
    """Central registry that collects all built-in tools + MCP tools."""

    def __init__(self, cwd, perm, cfg):
        self.cwd = Path(cwd)
        self.perm = perm
        self.cfg = cfg
        self.file_tools = FileTools(cwd, perm, cfg)
        self.git_tools = GitTools(cwd, perm)
        self.web_tools = WebTools()
        self.mcp = MCPManager(cfg)
        self.skill_tools = SkillTools(self.cwd)
        self._mcp_tools_loaded = False

    def get_tool_map(self):
        """Return dict of name -> callable for all tools."""
        tm = {
            # Shell
            "bash": self.bash,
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
            # Skills
            "use_skill": self.skill_tools.use_skill,
            "list_skills": self.skill_tools.list_skills,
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
            # Hayula Agents
            "hayula_run": self.hayula_run,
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

    def bash(self, command: str, timeout: int = 30) -> str:
        """Execute a shell command in the workspace directory."""
        if not command or not command.strip():
            return "Error: empty command"
        # Shell-safety gate (Gemini-derived): block/flag hostile command patterns
        try:
            from shell_safety import check as _ss_check
            _ok, _msg = _ss_check(command)
            if not _ok:
                return _msg
        except Exception:
            pass
        # Optional shared hayula-stack deterministic policy & JSONL audit log
        try:
            import importlib.util as _ilu
            _pol_path = Path(os.environ.get("HAYULA_STACK_HOME", str(Path.home() / ".hayula-stack"))) / "policy.py"
            if _pol_path.is_file():
                _spec = _ilu.spec_from_file_location("hayula_stack_policy", str(_pol_path))
                if _spec and _spec.loader:
                    _pm = _ilu.module_from_spec(_spec)
                    _spec.loader.exec_module(_pm)
                    _res = _pm.check_command(command)
                    _pm.audit_log("uta", "bash", command, _res["decision"], _res["reason"])
                    if _res["decision"] == "deny":
                        return f"BLOCKED by shared policy: {_res['reason']}"
        except Exception:
            pass
        if not self.perm.check(f"bash: {command}", "dangerous"):
            return "DENIED by permission policy"
        effective_timeout = max(1, min(int(timeout), 300))
        if effective_timeout < 180 and any(k in command for k in ("pip install", "npm install", "pkg install", "brew install", "apt install", "apt-get install", "uv pip")):
            effective_timeout = 180
        try:
            r = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                cwd=str(self.cwd),
                timeout=effective_timeout,
            )
            out = (r.stdout or "") + (f"\n[stderr]\n{r.stderr}" if r.stderr else "")
            out = out.strip() or f"(exit code {r.returncode}, no output)"
            if r.returncode != 0:
                out = f"[exit {r.returncode}]\n{out}"
            return out[:4000]
        except subprocess.TimeoutExpired:
            return f"Command timed out after {effective_timeout}s: {command}"
        except Exception as e:
            return f"Command error: {e}"

    def get_openai_tools(self) -> list[dict]:
        """Generate OpenAI-compatible function-calling schemas for all registered tools."""
        type_map = {
            int: "integer",
            float: "number",
            bool: "boolean",
            str: "string",
        }
        schemas = []
        for name, fn in sorted(self.get_tool_map().items()):
            doc = (inspect.getdoc(fn) or f"Execute {name}").splitlines()[0]
            sig = inspect.signature(fn)
            props = {}
            required = []
            for pname, param in sig.parameters.items():
                if pname == "self":
                    continue
                if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                    continue
                ann = param.annotation
                jtype = type_map.get(ann, "string")
                props[pname] = {"type": jtype}
                if param.default is inspect.Parameter.empty:
                    required.append(pname)
            schemas.append({
                "type": "function",
                "function": {
                    "name": name,
                    "description": doc,
                    "parameters": {
                        "type": "object",
                        "properties": props,
                        "required": required,
                    },
                },
            })
        return schemas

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

    def hayula_run(self, task: str, plan: bool = False) -> str:
        """Delegate a task (or parallel --plan) to hayula-agents."""
        import shutil, sys
        if not self.perm.check(f"hayula_run: {task[:80]}", "medium"):
            return "DENIED by permission policy"
        cmd = None
        if shutil.which("hayula"):
            cmd = ["hayula"]
        else:
            local_entry = self.cwd.parent / "hayula-agents" / "hayula_agents.py"
            if local_entry.exists():
                cmd = [sys.executable, str(local_entry)]
        if not cmd:
            return "hayula-agents not found. Install it or clone next to uta."
        if plan:
            cmd.append("--plan")
        cmd.extend(["--yes", task])
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(self.cwd), timeout=180)
            out = (r.stdout or "") + (f"\n[stderr]\n{r.stderr}" if r.stderr else "")
            return out.strip()[:4000] or f"(exit {r.returncode})"
        except Exception as e:
            return f"Hayula error: {e}"
