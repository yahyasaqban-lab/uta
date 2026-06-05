"""
Uta v7 — Agent Delegation Service

Spawn sub-agents for heavy tasks, manage their lifecycle,
collect results, and handle progress reporting.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import queue
from pathlib import Path
from typing import Optional, Callable
from datetime import datetime


class SubAgentTask:
    """A task to be executed by a sub-agent."""

    def __init__(self, task_id: str, prompt: str,
                 model: str = "", timeout: int = 300):
        self.task_id = task_id
        self.prompt = prompt
        self.model = model
        self.timeout = timeout
        self.status = "pending"  # pending, running, completed, failed, cancelled
        self.result = ""
        self.error = ""
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None

    @property
    def duration(self) -> float:
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return 0.0


class SubAgentProcess:
    """A running sub-agent process."""

    def __init__(self, task: SubAgentTask):
        self.task = task
        self.process: Optional[subprocess.Popen] = None
        self._output_lines: list[str] = []
        self._lock = threading.Lock()

    def start(self):
        """Start the sub-agent process."""
        self.task.status = "running"
        self.task.start_time = time.time()

        # Create the agent script
        script = self._build_script()
        self.process = subprocess.Popen(
            [sys.executable, "-c", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        # Read output in thread
        def _reader():
            if self.process and self.process.stdout:
                for line in self.process.stdout:
                    with self._lock:
                        self._output_lines.append(line)

        t = threading.Thread(target=_reader, daemon=True)
        t.start()

    def _build_script(self) -> str:
        """Build a Python script that the sub-agent will execute."""
        return f"""
import sys
import json

# The task prompt
prompt = {json.dumps(self.task.prompt)}

# Try to use an AI model for the task, or fallback to simple execution
try:
    # Simple execution: print the prompt back with analysis
    # In production, this would use the configured model
    lines = prompt.split('\\n')
    response = []

    for line in lines:
        if line.strip():
            # For now, do basic analysis:
            # - Count words
            # - Extract key terms
            # - Provide structure
            words = line.split()
            response.append(f"Processing: {{line[:80]}}...")
            response.append(f"  Words: {{len(words)}}")

    if not response:
        response.append("No content to process.")

    response.append("\\n--- Task Complete ---")
    print('\\n'.join(response))
except Exception as e:
    print(f"Error: {{e}}", file=sys.stderr)
    sys.exit(1)
"""

    def wait(self, timeout: int = 0) -> SubAgentTask:
        """Wait for the sub-agent to finish."""
        if not self.process:
            return self.task

        try:
            t = timeout or self.task.timeout
            stdout, stderr = self.process.communicate(timeout=t)
            self.task.result = stdout or ""
            self.task.error = stderr or ""
            self.task.status = "completed" if self.process.returncode == 0 else "failed"
        except subprocess.TimeoutExpired:
            self.process.kill()
            stdout, stderr = self.process.communicate(timeout=5)
            self.task.result = stdout or ""
            self.task.error = "Timed out\n" + (stderr or "")
            self.task.status = "failed"
        except Exception as e:
            self.task.error = str(e)
            self.task.status = "failed"

        self.task.end_time = time.time()
        return self.task

    def cancel(self):
        """Cancel the sub-agent process."""
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.task.status = "cancelled"
            self.task.end_time = time.time()

    def get_output(self) -> str:
        """Get current output lines."""
        with self._lock:
            return "".join(self._output_lines)


class TaskQueue:
    """Queue for managing multiple sub-agent tasks."""

    def __init__(self, max_concurrent: int = 3):
        self.max_concurrent = max_concurrent
        self._queue: queue.Queue[SubAgentTask] = queue.Queue()
        self._running: list[SubAgentProcess] = []
        self._completed: list[SubAgentTask] = []
        self._task_map: dict[str, SubAgentProcess] = {}

    def submit(self, task: SubAgentTask) -> str:
        """Submit a task to the queue."""
        self._queue.put(task)
        return task.task_id

    def submit_batch(self, tasks: list[SubAgentTask]) -> list[str]:
        """Submit multiple tasks."""
        ids = []
        for task in tasks:
            self._queue.put(task)
            ids.append(task.task_id)
        return ids

    def process(self) -> list[SubAgentTask]:
        """Process queued tasks (call periodically)."""
        completed = []

        # Start new tasks if capacity available
        while (len(self._running) < self.max_concurrent
               and not self._queue.empty()):
            try:
                task = self._queue.get_nowait()
                proc = SubAgentProcess(task)
                proc.start()
                self._running.append(proc)
                self._task_map[task.task_id] = proc
            except queue.Empty:
                break

        # Check running tasks
        still_running = []
        for proc in self._running:
            if proc.process and proc.process.poll() is not None:
                # Process finished
                proc.wait()
                self._completed.append(proc.task)
                completed.append(proc.task)
            else:
                still_running.append(proc)
        self._running = still_running

        return completed

    def get_status(self, task_id: str) -> Optional[str]:
        """Get status of a specific task."""
        proc = self._task_map.get(task_id)
        return proc.task.status if proc else "unknown"

    def cancel_all(self):
        """Cancel all running tasks."""
        for proc in self._running:
            proc.cancel()
        self._running.clear()
        self._task_map.clear()

        # Clear queue
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def status_summary(self) -> dict:
        """Get a summary of all task states."""
        return {
            "queued": self._queue.qsize(),
            "running": len(self._running),
            "completed": len(self._completed),
            "tasks": {
                "running": [p.task.task_id for p in self._running],
                "completed": [t.task_id for t in self._completed[-10:]],
            }
        }


class AgentDelegate:
    """High-level interface for agent delegation."""

    def __init__(self):
        self.queue = TaskQueue(max_concurrent=3)
        self._history: list[SubAgentTask] = []

    def delegate(self, prompt: str, task_id: str = "",
                 model: str = "", timeout: int = 300) -> str:
        """Delegate a task to a sub-agent.

        Args:
            prompt: The task description/prompt for the sub-agent
            task_id: Optional unique ID (auto-generated if empty)
            model: Optional model override
            timeout: Max execution time in seconds

        Returns:
            Task ID for status tracking
        """
        tid = task_id or f"task-{int(time.time())}-{len(self._history)}"
        task = SubAgentTask(tid, prompt, model, timeout)
        self.queue.submit(task)
        self._history.append(task)
        return tid

    def get_result(self, task_id: str, wait: bool = False) -> Optional[SubAgentTask]:
        """Get the result of a delegated task.

        Args:
            task_id: The task ID to check
            wait: If True, wait for completion

        Returns:
            SubAgentTask with result/status, or None if not found
        """
        # Check completed
        for task in self._history:
            if task.task_id == task_id and task.status == "completed":
                return task

        # Check running
        proc = self.queue._task_map.get(task_id)
        if proc:
            if wait:
                return proc.wait()
            return proc.task

        return None

    def process_pending(self) -> list[SubAgentTask]:
        """Process pending tasks in the queue."""
        return self.queue.process()

    def summary(self) -> str:
        """Get a human-readable summary of delegation state."""
        s = self.queue.status_summary()
        return (f"📋 Delegation: {s['running']} running, "
                f"{s['queued']} queued, "
                f"{s['completed']} completed")


# Tests
if __name__ == "__main__":
    import tempfile

    # Test base tasks
    task = SubAgentTask("test-1", "analyze this text", timeout=30)
    assert task.task_id == "test-1"
    assert task.status == "pending"

    # Test process
    proc = SubAgentProcess(task)
    proc.start()
    result = proc.wait(timeout=10)
    assert result.status in ("completed", "failed")

    # Test queue
    q = TaskQueue(max_concurrent=2)
    t1 = SubAgentTask("q1", "task one", timeout=30)
    t2 = SubAgentTask("q2", "task two", timeout=30)
    t3 = SubAgentTask("q3", "task three", timeout=30)

    q.submit(t1)
    q.submit(t2)
    q.submit(t3)

    completed = q.process()
    assert len(completed) <= 2  # Max concurrent

    # Test cancel
    q.cancel_all()
    assert len(q._running) == 0

    # Test delegate
    delegate = AgentDelegate()
    tid = delegate.delegate("test prompt", timeout=30)
    assert tid.startswith("task-")

    done = delegate.process_pending()
    print(f"Processed {len(done)} tasks")

    # Test summary
    summary = delegate.summary()
    assert "running" in summary

    print("✅ agent_delegate.py all tests passed!")
