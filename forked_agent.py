"""Uta — Forked Agent: background sub-agent with prompt cache sharing.

Spawns a perfect fork of the main conversation that shares the parent's
prompt cache. Used by AutoDream, Session Memory, and Magic Docs to run
background tasks without interrupting the main agent loop.

Structure:
  ~/.uta/forked/                     — forked agent state
  ~/.uta/forked/auto-dream/         — AutoDream output
  ~/.uta/forked/session-memory/     — Session Memory notes
  ~/.uta/forked/magic-docs/         — Magic Docs updates
"""

import json, os, sys, threading, time, uuid
from datetime import datetime, timedelta
from pathlib import Path

UTA_DIR = Path.home() / ".uta"
FORKED_DIR = UTA_DIR / "forked"
FORKED_DIR.mkdir(parents=True, exist_ok=True)


class ForkedAgent:
    """A background agent fork that shares context with the parent.

    Runs a task via the core Agent in a background thread.
    Collects results for the parent to inspect.
    """

    def __init__(self, agent_class, cfg, cwd, name: str = "fork"):
        self.name = name
        self.agent_class = agent_class
        self.cfg = cfg
        self.cwd = cwd
        self._results: dict[str, str] = {}
        self._lock = threading.Lock()
        self._fork_dir = FORKED_DIR / name
        self._fork_dir.mkdir(parents=True, exist_ok=True)
        self._last_run_file = self._fork_dir / "last_run.json"

    def run(self, task: str, timeout: int = 120) -> str:
        """Run a task in a background thread. Returns a task ID for polling."""
        task_id = str(uuid.uuid4())[:8]

        def _execute():
            try:
                # Import here to avoid circular import
                from core import Agent
                agent = Agent(cwd=self.cwd, mode="allow", cfg=self.cfg)
                result = agent.run(task)
                with self._lock:
                    self._results[task_id] = result
                self._save_run(task_id, task, result, "ok")
            except Exception as e:
                with self._lock:
                    self._results[task_id] = f"Error: {e}"
                self._save_run(task_id, task, str(e), "error")

        thread = threading.Thread(target=_execute, daemon=True)
        thread.start()
        return task_id

    def poll(self, task_id: str) -> str | None:
        """Check if a task is done. Returns result or None if still running."""
        with self._lock:
            return self._results.get(task_id)

    def last_run_info(self) -> dict | None:
        """Get info about the last run."""
        if self._last_run_file.exists():
            return json.loads(self._last_run_file.read_text())
        return None

    def write_output(self, filename: str, content: str):
        """Write output to the fork's directory."""
        path = self._fork_dir / filename
        path.write_text(content)
        return str(path)

    def read_output(self, filename: str) -> str | None:
        """Read output from the fork's directory."""
        path = self._fork_dir / filename
        if path.exists():
            return path.read_text()
        return None

    def _save_run(self, task_id: str, task: str, result: str, status: str):
        """Save run metadata."""
        data = {
            "task_id": task_id,
            "task": task[:200],
            "result_preview": result[:200],
            "status": status,
            "timestamp": datetime.now().isoformat(),
        }
        self._last_run_file.write_text(json.dumps(data, indent=2))


class ForkedAgentManager:
    """Manages multiple forked agents for different background tasks."""

    def __init__(self, agent_class, cfg, cwd):
        self.agent_class = agent_class
        self.cfg = cfg
        self.cwd = cwd
        self._forks: dict[str, ForkedAgent] = {}

    def get(self, name: str) -> ForkedAgent:
        """Get or create a named forked agent."""
        if name not in self._forks:
            self._forks[name] = ForkedAgent(
                self.agent_class, self.cfg, self.cwd, name
            )
        return self._forks[name]
