"""Uta — Persistent task queue with priorities and scheduling.

Provides:
- Priority queue (high, normal, low)
- Persistent storage (JSON file)
- Task status tracking (queued, running, completed, failed)
- Dependencies between tasks
- Retry with backoff
"""

import json, time, uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

QUEUE_PATH = Path.home() / ".uta" / "queue.json"

PRIORITIES = {"high": 0, "normal": 1, "low": 2}


class Task:
    """A single work item in the queue."""

    def __init__(self, goal: str, priority: str = "normal", context: str = "",
                 tags: list[str] | None = None, depends_on: list[str] | None = None,
                 max_retries: int = 2, task_id: str | None = None):
        self.id = task_id or str(uuid.uuid4())[:12]
        self.goal = goal
        self.priority = priority
        self.context = context
        self.tags = tags or []
        self.depends_on = depends_on or []
        self.max_retries = max_retries
        self.retry_count = 0
        self.status = "queued"  # queued, running, completed, failed, cancelled
        self.created_at = datetime.now().isoformat()
        self.started_at: str | None = None
        self.completed_at: str | None = None
        self.result: str | None = None
        self.error: str | None = None
        self.next_retry_at: str | None = None

    @property
    def priority_order(self) -> int:
        return PRIORITIES.get(self.priority, 1)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "goal": self.goal,
            "priority": self.priority,
            "context": self.context,
            "tags": self.tags,
            "depends_on": self.depends_on,
            "max_retries": self.max_retries,
            "retry_count": self.retry_count,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "result": self.result,
            "error": self.error,
            "next_retry_at": self.next_retry_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Task":
        t = cls(
            goal=data["goal"],
            priority=data.get("priority", "normal"),
            context=data.get("context", ""),
            tags=data.get("tags", []),
            depends_on=data.get("depends_on", []),
            max_retries=data.get("max_retries", 2),
            task_id=data["id"],
        )
        t.retry_count = data.get("retry_count", 0)
        t.status = data.get("status", "queued")
        t.created_at = data.get("created_at", t.created_at)
        t.started_at = data.get("started_at")
        t.completed_at = data.get("completed_at")
        t.result = data.get("result")
        t.error = data.get("error")
        t.next_retry_at = data.get("next_retry_at")
        return t


class TaskQueue:
    """Persistent priority task queue."""

    def __init__(self):
        self._tasks: dict[str, Task] = {}
        self._load()

    def _load(self):
        if QUEUE_PATH.exists():
            try:
                data = json.loads(QUEUE_PATH.read_text())
                for d in data:
                    t = Task.from_dict(d)
                    self._tasks[t.id] = t
            except Exception:
                self._tasks = {}

    def _save(self):
        data = [t.to_dict() for t in self._tasks.values()]
        QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
        QUEUE_PATH.write_text(json.dumps(data, indent=2))

    def add(self, goal: str, priority: str = "normal", context: str = "",
            tags: list[str] | None = None, depends_on: list[str] | None = None) -> str:
        """Add a task to the queue. Returns task ID."""
        t = Task(goal=goal, priority=priority, context=context,
                 tags=tags, depends_on=depends_on)
        self._tasks[t.id] = t
        self._save()
        return t.id

    def next_task(self) -> Task | None:
        """Get the next task to execute (highest priority, dependencies met)."""
        now = datetime.now()
        candidates = []
        for t in self._tasks.values():
            if t.status != "queued":
                continue
            # Check retry delay
            if t.next_retry_at:
                try:
                    retry_time = datetime.fromisoformat(t.next_retry_at)
                    if now < retry_time:
                        continue
                except Exception:
                    pass
            # Check dependencies
            deps_met = all(
                self._tasks.get(dep_id) and self._tasks[dep_id].status == "completed"
                for dep_id in t.depends_on
            )
            if not deps_met:
                continue
            candidates.append(t)

        if not candidates:
            return None
        # Sort by priority then creation time
        candidates.sort(key=lambda x: (x.priority_order, x.created_at))
        return candidates[0]

    def start_task(self, task_id: str) -> bool:
        """Mark a task as running."""
        t = self._tasks.get(task_id)
        if not t:
            return False
        t.status = "running"
        t.started_at = datetime.now().isoformat()
        self._save()
        return True

    def complete_task(self, task_id: str, result: str):
        """Mark a task as completed."""
        t = self._tasks.get(task_id)
        if not t:
            return
        t.status = "completed"
        t.completed_at = datetime.now().isoformat()
        t.result = result[:5000]
        self._save()

    def fail_task(self, task_id: str, error: str):
        """Mark a task as failed (with retry logic)."""
        t = self._tasks.get(task_id)
        if not t:
            return
        t.retry_count += 1
        t.error = error[:2000]

        if t.retry_count < t.max_retries:
            # Schedule retry with exponential backoff
            delay = 30 * (2 ** (t.retry_count - 1))  # 30s, 60s, 120s...
            retry_time = datetime.now() + timedelta(seconds=delay)
            t.next_retry_at = retry_time.isoformat()
            t.status = "queued"
        else:
            t.status = "failed"
            t.completed_at = datetime.now().isoformat()

        self._save()

    def cancel_task(self, task_id: str):
        """Cancel a queued task."""
        t = self._tasks.get(task_id)
        if not t:
            return
        t.status = "cancelled"
        t.completed_at = datetime.now().isoformat()
        self._save()

    def get_task(self, task_id: str) -> Task | None:
        return self._tasks.get(task_id)

    def list_tasks(self, status: str | None = None, limit: int = 20) -> list[Task]:
        tasks = list(self._tasks.values())
        if status:
            tasks = [t for t in tasks if t.status == status]
        tasks.sort(key=lambda x: (x.priority_order, x.created_at))
        return tasks[:limit]

    def stats(self) -> dict:
        counts = {"queued": 0, "running": 0, "completed": 0, "failed": 0, "cancelled": 0}
        for t in self._tasks.values():
            s = t.status
            counts[s] = counts.get(s, 0) + 1
        return counts

    def pending_count(self) -> int:
        return sum(1 for t in self._tasks.values() if t.status == "queued")

    def clear_completed(self):
        """Remove completed/failed tasks older than 24h."""
        cutoff = datetime.now() - timedelta(hours=24)
        to_remove = []
        for tid, t in self._tasks.items():
            if t.status in ("completed", "failed", "cancelled") and t.completed_at:
                try:
                    ct = datetime.fromisoformat(t.completed_at)
                    if ct < cutoff:
                        to_remove.append(tid)
                except Exception:
                    pass
        for tid in to_remove:
            del self._tasks[tid]
        if to_remove:
            self._save()
        return len(to_remove)
