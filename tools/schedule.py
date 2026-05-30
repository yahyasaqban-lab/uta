"""Uta — Schedule/Cron system.

Provides in-process task scheduling using a simple JSON schedule file.
Supports cron-like expressions (minute hour day month weekday).

Usage:
  schedule_add('daily_build', '0 9 * * *', 'bash build.sh')
  schedule_list()
  schedule_remove('daily_build')
"""

import json, re, subprocess, time, threading
from datetime import datetime, timedelta
from pathlib import Path


class Scheduler:
    """Simple cron scheduler. Runs in a background thread."""

    def __init__(self, cfg):
        self.cfg = cfg
        schedule_rel = cfg.get("schedule_path", ".uta/schedule.json")
        self._schedule_file = Path(schedule_rel)
        if not self._schedule_file.is_absolute():
            self._schedule_file = Path.home() / ".uta" / schedule_rel.split("/")[-1]
        self._schedule_file.parent.mkdir(parents=True, exist_ok=True)
        self._jobs: dict = {}
        self._load()

    def _load(self):
        if self._schedule_file.exists():
            try:
                self._jobs = json.loads(self._schedule_file.read_text())
            except Exception:
                self._jobs = {}
        else:
            self._jobs = {}

    def _save(self):
        self._schedule_file.write_text(json.dumps(self._jobs, indent=2))

    def _parse_cron(self, expr: str) -> tuple:
        """Parse a 5-field cron expression into a tuple of ints."""
        fields = expr.strip().split()
        if len(fields) != 5:
            raise ValueError(f"Invalid cron expression: {expr}. Use: minute hour day month weekday")
        return tuple(fields)

    def _matches(self, cron_fields: tuple, dt: datetime) -> bool:
        """Check if datetime matches a cron expression."""
        now_parts = [dt.minute, dt.hour, dt.day, dt.month, dt.weekday()]
        for field, val in zip(cron_fields, now_parts):
            if field == "*":
                continue
            if "," in field:
                if str(val) not in field.split(","):
                    return False
            elif "-" in field:
                parts = field.split("-")
                if not (int(parts[0]) <= val <= int(parts[1])):
                    return False
            else:
                try:
                    if int(field) != val:
                        return False
                except ValueError:
                    return False
        return True

    def add(self, name: str, cron_expr: str, task: str) -> str:
        """Add a scheduled task.
        cron_expr: 5-field cron expression (minute hour day month weekday)
        task: shell command to execute
        """
        if name in self._jobs:
            return f"Job '{name}' already exists. Remove it first."
        try:
            fields = self._parse_cron(cron_expr)
        except ValueError as e:
            return str(e)

        self._jobs[name] = {
            "cron": cron_expr,
            "task": task,
            "last_run": None,
            "created": datetime.now().isoformat(),
        }
        self._save()
        return f"✅ Scheduled '{name}': {cron_expr} → {task[:60]}"

    def remove(self, name: str) -> str:
        """Remove a scheduled task."""
        if name not in self._jobs:
            return f"Job '{name}' not found"
        del self._jobs[name]
        self._save()
        return f"Removed '{name}'"

    def list_jobs(self) -> str:
        """List all scheduled tasks."""
        self._load()
        if not self._jobs:
            return "No scheduled jobs."
        lines = []
        for name, job in self._jobs.items():
            last = job.get("last_run", "never")
            lines.append(f"  {name}: cron='{job['cron']}' task='{job['task'][:50]}' last_run={last}")
        return "\n".join(lines)

    def check_and_run(self) -> list[str]:
        """Check all jobs and run any that are due. Returns list of output strings."""
        self._load()
        now = datetime.now()
        results = []
        for name, job in self._jobs.items():
            try:
                fields = self._parse_cron(job["cron"])
                if self._matches(fields, now):
                    r = subprocess.run(
                        ["/bin/bash", "-c", job["task"]],
                        capture_output=True, text=True, timeout=120
                    )
                    output = r.stdout[:1000] if r.stdout else ""
                    if r.stderr:
                        output += f"\n[stderr]\n{r.stderr[:500]}"
                    # Update last_run
                    job["last_run"] = now.isoformat()
                    self._save()
                    results.append(f"[{name}] {output[:500]}")
            except Exception as e:
                results.append(f"[{name}] Error: {e}")
        return results
