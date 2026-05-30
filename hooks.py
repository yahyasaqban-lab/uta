"""Uta — Deterministic pre/post tool hooks system.

Hooks are shell commands that run BEFORE or AFTER specific tools.
Configured in .uta/hooks.json in the project root.
The agent CANNOT bypass hooks — they run at the tool level.

Example .uta/hooks.json:
{
  "pre": {
    "write": ["black --check {path}"],
    "edit": ["black --check {path}"],
    "bash": []
  },
  "post": {
    "write": ["black {path}", "python3 -m py_compile {path}"],
    "*": ["git status --short"]
  }
}

Wildcard "*" matches any tool as a fallback.
{path} is replaced with the file path for file operations.
"""

import json, subprocess
from pathlib import Path


class HookRunner:
    def __init__(self, cwd: Path):
        self.cwd = cwd
        self._hooks = self._load()

    def _load(self) -> dict:
        """Load hooks from .uta/hooks.json in the current directory."""
        # Look in cwd + parents
        p = self.cwd / ".uta" / "hooks.json"
        if p.exists():
            try:
                return json.loads(p.read_text())
            except Exception:
                pass
        return {"pre": {}, "post": {}}

    def run(self, phase: str, tool_name: str, path: str | None = None) -> list[str]:
        """Run hooks for a given phase ('pre' or 'post'), tool_name, and optional path.
        Returns list of hook outputs (empty = all passed).
        """
        hooks = self._hooks.get(phase, {})
        results = []

        # Get hooks for this specific tool
        tool_hooks = hooks.get(tool_name, [])
        # Get wildcard hooks
        wild_hooks = hooks.get("*", [])

        all_hooks = tool_hooks + wild_hooks

        for cmd in all_hooks:
            if not cmd or not isinstance(cmd, str):
                continue
            # Replace {path} placeholder
            actual_cmd = cmd.replace("{path}", path or ".")
            try:
                r = subprocess.run(
                    ["/bin/bash", "-c", actual_cmd],
                    capture_output=True, text=True, timeout=30,
                    cwd=self.cwd
                )
                if r.returncode != 0:
                    output = r.stdout[:500] or r.stderr[:500]
                    results.append(f"  ⚠️ Hook failed: {cmd}\n  {output}")
                else:
                    output = r.stdout[:200].strip()
                    if output:
                        results.append(f"  ✓ {output}")
            except subprocess.TimeoutExpired:
                results.append(f"  ⚠️ Hook timed out: {cmd}")
            except Exception as e:
                results.append(f"  ⚠️ Hook error: {e}")

        return results

    def has_hooks(self, phase: str, tool_name: str) -> bool:
        """Check if there are hooks for a given phase/tool."""
        hooks = self._hooks.get(phase, {})
        return bool(hooks.get(tool_name)) or bool(hooks.get("*"))
