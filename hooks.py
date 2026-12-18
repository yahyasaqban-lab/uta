"""Uta — Crash-style hook protocol.

Hooks are shell commands wired to tool lifecycle events.

Events (mirrors crush/internal/hooks):
  PreToolUse   — runs before a tool. Can ALLOW, DENY (block the call), or REWRITE args.
  PostToolUse  — runs after a tool succeeds. Can REPLACE its output.
  PostToolUseFailure — runs after a tool fails. Can add guidance.
  SessionEnd   — runs when the session ends. Fire-and-forget.

Config (.uta/hooks.json) — either the legacy dict form (still supported):
  {"pre": {"bash": [...]}, "post": {...}}
or the event form:
  {"hooks": [
     {"event": "PreToolUse", "matcher": "write|edit", "command": "deny_if_path {args.file}"},
     {"event": "PostToolUse", "matcher": "*", "command": "lint {args.file}"}
  ]}

Hook exit-code protocol (Crush-derived):
  exit 0        → allow / pass (stdout may feed as output or context)
  exit 2        → PreToolUse: DENY this tool call (stderr = reason shown to agent)
                  PostToolUseFailure: advisory only
  exit 49 (UTE_BANCODE) → halt the whole turn/session
  other         → treat as hook failure; UTA's on_error policy decides:
                  "allow" (default, Crush OnErrorAllow) or "deny"

Rewrites (stdout JSON, optional):
  {"decision": "allow"|"deny", "reason": "...", "rewrite": {...}}
  PostToolUse: {"decision": "allow", "output": "..."} replaces tool output.
"""

import json
import os
import subprocess
from pathlib import Path

HALT_EXIT = 49          # crush HaltExitCode
DENY_EXIT = 2           # crush block-current-tool exit

TOOL_CALL_EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure")


class HookVerdict:
    """Result of evaluating hooks for one event."""

    def __init__(self):
        self.allow = True          # False → deny tool call
        self.halt = False          # True → stop the turn
        self.deny_reason = ""
        self.halt_reason = ""
        self.rewrite = None        # dict → replacement tool input (PreToolUse)
        self.replacement_output = None  # str → replacement tool result (PostToolUse)
        self.messages = []         # human-readable notes appended to tool results

    @property
    def blocked(self):
        return not self.allow or self.halt


class HookRunner:
    def __init__(self, cwd: Path):
        self.cwd = Path(cwd)
        self._hooks, self._on_error = self._load()

    # ---------- config ----------

    def _load(self):
        """Load .uta/hooks.json from cwd (walk up parents like before)."""
        p = self.cwd / ".uta" / "hooks.json"
        if not p.exists():
            # walk parents
            for parent in self.cwd.parents:
                if (parent / ".uta" / "hooks.json").exists():
                    p = parent / ".uta" / "hooks.json"
                    break
        if not p.exists():
            return {}, "allow"
        try:
            raw = json.loads(p.read_text())
        except Exception:
            return {}, "allow"

        on_error = raw.get("on_error", "allow")  # "allow" | "deny"
        entries = raw.get("hooks")
        if isinstance(entries, list):
            # Event form. Normalize matcher to regex-ish dict keyed per phase.
            phases = {"PreToolUse": "pre", "PostToolUse": "post",
                      "PostToolUseFailure": "post_failure", "SessionEnd": "session"}
            out = {k: [] for k in phases.values()}
            for h in entries:
                ev = h.get("event")
                phase = phases.get(ev)
                if not phase:
                    continue
                out[phase].append({
                    "matcher": h.get("matcher", "*"),
                    "command": h.get("command"),
                })
            return out, on_error
        # Legacy form: {"pre": {...}, "post": {...}} — wrap as phase lists
        legacy = {}
        for phase in ("pre", "post", "session", "post_failure"):
            per_tool = raw.get(phase, {})
            entries = []
            if isinstance(per_tool, dict):
                for tool, cmds in per_tool.items():
                    if isinstance(cmds, str):
                        cmds = [cmds]
                    for c in cmds or []:
                        entries.append({"matcher": tool, "command": c})
            elif isinstance(per_tool, list):
                for c in per_tool:
                    entries.append({"matcher": "*", "command": c})
            legacy[phase] = entries
        return legacy, on_error

    # ---------- matching ----------

    def _match(self, matcher: str, tool_name: str) -> bool:
        if matcher == "*" or matcher == tool_name:
            return True
        # pipe-alternation: "write|edit"
        return tool_name in [m.strip() for m in matcher.split("|")]

    # ---------- execution ----------

    def _run_one(self, command: str, env_extra: dict) -> tuple[int, str, str]:
        env = dict(os.environ)
        env["UTA_TOOL"] = env_extra.get("tool", "")
        if env_extra.get("path"):
            env["UTA_PATH"] = env_extra["path"]
        if env_extra.get("input"):
            env["UTA_INPUT"] = str(env_extra["input"])[:4096]
        if env_extra.get("result"):
            env["UTA_RESULT"] = str(env_extra["result"])[:4096]
        env["UTA_CWD"] = str(self.cwd)
        try:
            r = subprocess.run(["/bin/bash", "-c", command],
                               capture_output=True, text=True,
                               timeout=env_extra.pop("timeout", 30),
                               cwd=self.cwd, env=env)
            return r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            return -1, "", "hook timeout"
        except Exception as e:  # noqa: BLE001
            return -2, "", str(e)

    def _parse_verdict(self, stdout: str) -> dict | None:
        s = stdout.strip()
        if not s.startswith("{"):
            return None
        try:
            obj = json.loads(s)
            return obj if isinstance(obj, dict) else None
        except Exception:  # noqa: BLE001
            return None

    # ---------- public API ----------

    def pre(self, tool_name: str, path: str | None = None, tool_input=None) -> HookVerdict:
        """Run PreToolUse hooks. Returns verdict; on deny/halt, caller must stop."""
        v = HookVerdict()
        for h in self._hooks.get("pre", []):
            if not self._match(h["matcher"], tool_name):
                continue
            cmd = str(h.get("command") or "").replace("{path}", path or ".")
            if not cmd:
                continue
            rc, out, err = self._run_one(cmd, {"tool": tool_name, "path": path or "",
                                               "input": json.dumps(tool_input, ensure_ascii=False) if tool_input is not None else ""})
            verdict = self._parse_verdict(out)
            if rc == DENY_EXIT:
                v.allow = False
                v.deny_reason = (err or out).strip()[:500]
                return v
            if rc == HALT_EXIT:
                v.halt = True
                v.halt_reason = (err or out).strip()[:500]
                return v
            if rc == 0:
                if verdict:
                    if verdict.get("decision") == "deny":
                        v.allow = False
                        v.deny_reason = str(verdict.get("reason", "denied by hook"))[:500]
                        return v
                    if isinstance(verdict.get("rewrite"), dict):
                        v.rewrite = verdict["rewrite"]
                note = out.strip()
                if note:
                    v.messages.append(f"  ✓ {note[:200]}")
            else:
                note = self._failure_note(cmd, rc, err or out)
                if note:
                    v.messages.append(note)
                    if self._on_error == "deny":
                        v.allow = False
                        v.deny_reason = note
                        return v
        return v

    def post(self, tool_name: str, path: str | None, result: str) -> tuple[HookVerdict, str]:
        """Run PostToolUse hooks. Returns (verdict, result_text) — result may be replaced."""
        v = HookVerdict()
        out_result = result
        for h in self._hooks.get("post", []):
            if not self._match(h["matcher"], tool_name):
                continue
            cmd = str(h.get("command") or "").replace("{path}", path or ".")
            if not cmd:
                continue
            rc, stdout, err = self._run_one(
                cmd, {"tool": tool_name, "path": path or "", "result": result})
            verdict = self._parse_verdict(stdout)
            if rc == HALT_EXIT:
                v.halt = True
                v.halt_reason = (err or stdout).strip()[:500]
                return v, out_result
            if rc == 0:
                if verdict and isinstance(verdict.get("output"), str):
                    out_result = verdict["output"]
                else:
                    note = stdout.strip()
                    if note:
                        v.messages.append(f"  ✓ {note[:200]}")
            else:
                note = self._failure_note(cmd, rc, err or stdout)
                if note:
                    v.messages.append(note)
        return v, out_result

    def post_failure(self, tool_name: str, error: str) -> HookVerdict:
        v = HookVerdict()
        for h in self._hooks.get("post_failure", []):
            if not self._match(h["matcher"], tool_name):
                continue
            cmd = str(h.get("command") or "")
            if not cmd:
                continue
            rc, stdout, _ = self._run_one(cmd, {"tool": tool_name, "result": error})
            if rc == 0 and stdout.strip():
                v.messages.append(f"  ⚠️ {stdout.strip()[:300]}")
        return v

    def session_end(self):
        for h in self._hooks.get("session", []):
            cmd = str(h.get("command") or "")
            if cmd:
                try:
                    subprocess.run(["/bin/bash", "-c", cmd], cwd=self.cwd, timeout=10)
                except Exception:  # noqa: BLE001
                    pass

    def _failure_note(self, cmd: str, rc: int, err: str) -> str | None:
        snippet = (err or "").strip()[:300]
        return f"  ⚠️ Hook failed ({cmd!r}, exit {rc}): {snippet}" if snippet else \
               f"  ⚠️ Hook failed ({cmd!r}, exit {rc})"

    # ---------- back-compat (v7.1 callers still use this) ----------

    def run(self, phase: str, tool_name: str, path: str | None = None) -> list[str]:
        """Legacy entrypoint used by existing core.py paths. Returns message lines."""
        if phase == "pre":
            v = self.pre(tool_name, path)
            if not v.allow:
                return [f"  ⛔ Blocked by hook: {v.deny_reason}"]
            if v.halt:
                return [f"  ⛔ Halted by hook: {v.halt_reason}"]
            if v.rewrite is not None:
                return [f"  ↻ Hook rewrote input: {json.dumps(v.rewrite, ensure_ascii=False)[:200]}"]
            return v.messages
        if phase == "post":
            v = HookVerdict()  # informational only in legacy mode
            return v.messages
        return []

    def has_hooks(self, phase: str, tool_name: str) -> bool:
        key = {"pre": "pre", "post": "post", "post_failure": "post_failure",
               "session": "session"}.get(phase, phase)
        return any(self._match(h["matcher"], tool_name) for h in self._hooks.get(key, []))