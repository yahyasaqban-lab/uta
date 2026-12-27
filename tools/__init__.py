"""Uta — Tool Registry + MCP Bridge"""

import inspect
import os
import re
import select
import signal
import subprocess
import threading
import time
from pathlib import Path

from .files import FileTools
from .git import GitTools
from .web import WebTools
from .browser import PlaywrightBrowser
from .mcp import MCPManager
from .skills import SkillTools

_ANSI_STRIP_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


class ToolRegistry:
    """Central registry that collects all built-in tools + MCP tools."""

    def __init__(self, cwd, perm, cfg, siyaq=None, llm_call=None):
        self.cwd = Path(cwd)
        self.perm = perm
        self.cfg = cfg
        self.siyaq = siyaq
        self.llm_call = llm_call
        self.file_tools = FileTools(cwd, perm, cfg)
        self.git_tools = GitTools(cwd, perm)
        self.browser = PlaywrightBrowser(self.cwd, perm, cfg)
        self.web_tools = WebTools(browser=self.browser)
        self.mcp = MCPManager(cfg)
        self.skill_tools = SkillTools(self.cwd)
        self._mcp_tools_loaded = False
        self.on_output = None
        self.stop_event = None

    def close(self):
        """Release persistent runtime resources (e.g., Playwright browser session)."""
        try:
            self.browser.close()
        except Exception:
            pass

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
            # Web & Browser (Playwright runtime)
            "web_search": self.web_tools.search,
            "web_fetch": self.web_tools.fetch,
            "browser_action": self.browser.action,
            "browser_screenshot": self.browser.screenshot,
            "deep_research": self.deep_research,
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

    @staticmethod
    def _kill_proc_group(proc: subprocess.Popen) -> None:
        try:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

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

        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        on_output = self.on_output
        stop_event = self.stop_event
        t0 = time.monotonic()
        chunks: list[bytes] = []
        partial_line = ""
        last_emit = 0.0
        timed_out = False
        stopped = False

        def emit_line(raw_line: str, force: bool = False) -> None:
            nonlocal last_emit
            if not on_output:
                return
            clean = _ANSI_STRIP_RE.sub("", raw_line).strip()
            if not clean:
                return
            now = time.monotonic()
            if force or (now - last_emit) >= 0.125:
                last_emit = now
                try:
                    on_output("bash", clean[:160])
                except Exception:
                    pass

        try:
            proc = subprocess.Popen(
                command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=str(self.cwd),
                env=env,
                start_new_session=(os.name == "posix"),
            )
        except Exception as e:
            return f"Command error: {e}"

        try:
            assert proc.stdout is not None
            if os.name == "posix":
                fd = proc.stdout.fileno()
                while True:
                    if stop_event is not None and stop_event.is_set():
                        stopped = True
                        self._kill_proc_group(proc)
                        break
                    if (time.monotonic() - t0) > effective_timeout:
                        timed_out = True
                        self._kill_proc_group(proc)
                        break
                    r, _, _ = select.select([fd], [], [], 0.1)
                    if r:
                        data = os.read(fd, 4096)
                        if not data:
                            break
                        chunks.append(data)
                        text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
                        partial_line += text
                        if "\n" in partial_line:
                            lines = partial_line.split("\n")
                            partial_line = lines.pop()
                            for ln in lines:
                                emit_line(ln)
                        elif partial_line.strip():
                            emit_line(partial_line)
                    elif proc.poll() is not None:
                        break
            else:
                def _reader():
                    nonlocal partial_line
                    for raw in iter(proc.stdout.readline, b""):
                        chunks.append(raw)
                        ln = raw.decode("utf-8", errors="replace")
                        emit_line(ln)
                th = threading.Thread(target=_reader, daemon=True)
                th.start()
                while th.is_alive():
                    if stop_event is not None and stop_event.is_set():
                        stopped = True
                        self._kill_proc_group(proc)
                        break
                    if (time.monotonic() - t0) > effective_timeout:
                        timed_out = True
                        self._kill_proc_group(proc)
                        break
                    th.join(0.1)

            if partial_line.strip():
                emit_line(partial_line, force=True)
        finally:
            try:
                if proc.stdout:
                    proc.stdout.close()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.0)
            except Exception:
                self._kill_proc_group(proc)
                try:
                    proc.wait(timeout=0.5)
                except Exception:
                    pass

        out = b"".join(chunks).decode("utf-8", errors="replace").strip()
        if len(out) > 4000:
            out = out[:1500] + "\n...\n" + out[-2400:]

        if stopped:
            return "[stopped by user]" + (f"\n{out}" if out else "")
        if timed_out:
            msg = f"Command timed out after {effective_timeout}s: {command}"
            return f"{msg}\n{out}" if out else msg

        rc = proc.returncode if proc.returncode is not None else -1
        out = out or f"(exit code {rc}, no output)"
        if rc != 0:
            out = f"[exit {rc}]\n{out}"
        return out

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

    def deep_research(self, topic: str, depth: str = "standard", save_report: bool = True, max_sources: int = 8) -> str:
        """Run multi-step deep research (plan -> parallel search & fetch -> Siyaq compression -> cited Markdown report)."""
        try:
            from deep_research import DeepResearchRunner

            runner = DeepResearchRunner(
                cwd=self.cwd,
                web_tools=self.web_tools,
                siyaq=self.siyaq,
                llm_call=self.llm_call,
            )
            return runner.run(
                topic=topic,
                depth=depth,
                save_report=bool(save_report),
                max_sources=int(max_sources or 8),
                on_output=self.on_output,
                stop_event=self.stop_event,
            )
        except Exception as e:
            return f"Deep research error: {e}"
