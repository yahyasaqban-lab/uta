"""Uta — Multi-agent orchestrator.

Spawns, supervises, and merges results from multiple agents.
Supports:
- Supervisor pattern: one agent supervises N workers
- Pipeline: chains of agents passing results
- Fan-out: parallel independent tasks
- Result merging with conflict resolution
"""

import json, sys, threading, time, uuid
from datetime import datetime
from pathlib import Path

# Add parent to path
UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from core import Agent
from config import Config
from task_queue import TaskQueue


class Orchestra:
    """
    Orchestrator for multi-agent workflows.

    Modes:
    - supervisor: one OrchestratorAgent delegates to N WorkerAgents, reviews results
    - pipeline: agents run in sequence, output of one feeds next
    - fan_out: N agents run in parallel on the same or different tasks

    Each agent gets its own isolated Agent instance with independent context.
    """

    def __init__(self, cwd: Path, cfg: Config):
        self.cwd = cwd
        self.cfg = cfg
        self.queue = TaskQueue()
        self._workers: dict[str, threading.Thread] = {}

    # ── Supervisor Mode ──

    def supervisor(self, plan: str, subtasks: list[dict], max_workers: int = 3) -> list[dict]:
        """
        Supervisor mode: creates an orchestrator agent that reviews worker results.

        plan: high-level plan description
        subtasks: list of {id, goal, context} dicts
        max_workers: concurrent agents
        """
        results = []
        task_ids = []

        # Submit all subtasks
        for st in subtasks:
            tid = self.queue.add(
                goal=st["goal"],
                context=st.get("context", ""),
                priority="high",
            )
            task_ids.append((tid, st.get("id", tid)))

        # Run workers (up to max_workers at a time)
        available = list(task_ids)
        running = {}

        while available or running:
            # Launch new workers up to max_workers
            while len(running) < max_workers and available:
                tid, sid = available.pop(0)
                t = self.queue.get_task(tid)
                if not t:
                    continue
                self.queue.start_task(tid)
                thread = threading.Thread(
                    target=self._worker_run,
                    args=(tid, t.goal, t.context),
                    daemon=True,
                )
                thread.start()
                running[tid] = (thread, sid)

            # Check completed
            completed = []
            for tid, (thread, sid) in running.items():
                if not thread.is_alive():
                    task = self.queue.get_task(tid)
                    if task:
                        results.append({
                            "id": sid,
                            "status": task.status,
                            "result": task.result,
                            "error": task.error,
                        })
                    completed.append(tid)
            for tid in completed:
                del running[tid]

            if not available and not running:
                break

            time.sleep(0.5)

        # Review phase: supervisor reviews all results
        review = self._supervisor_review(plan, results)
        return {
            "results": results,
            "review": review,
        }

    def _worker_run(self, tid: str, goal: str, context: str):
        """Run a single worker agent."""
        try:
            agent = Agent(cwd=self.cwd, mode="allow", cfg=self.cfg)
            full_task = goal
            if context:
                full_task = f"{context}\n\nTask: {goal}"
            result = agent.run(full_task)
            self.queue.complete_task(tid, result)
        except Exception as e:
            self.queue.fail_task(tid, str(e))

    def _supervisor_review(self, plan: str, results: list[dict]) -> str:
        """Have a supervisor agent review all worker results."""
        try:
            supervisor = Agent(cwd=self.cwd, mode="allow", cfg=self.cfg)
            review_prompt = (
                f"## Plan\n{plan}\n\n"
                f"## Results from Workers\n"
                + "\n\n".join(
                    f"### Task {r.get('id', '?' )}\nStatus: {r.get('status', '?')}\n"
                    f"Result: {r.get('result', 'N/A')[:1000]}"
                    for r in results
                )
                + "\n\nReview these results. Identify issues, conflicts, gaps. "
                "Provide a consolidated summary and next steps. Say DONE when finished."
            )
            return supervisor.run(review_prompt)
        except Exception as e:
            return f"Review error: {e}"

    # ── Pipeline Mode ──

    def pipeline(self, steps: list[dict]) -> list[str]:
        """
        Pipeline mode: agents run in sequence, passing context.

        steps: [{name, prompt, context_template}]
        context_template uses {prev_result} as placeholder
        """
        prev_result = ""
        outputs = []

        for i, step in enumerate(steps):
            print(f"\n🔄 Pipeline step {i+1}/{len(steps)}: {step.get('name', step['prompt'][:40])}")
            agent = Agent(cwd=self.cwd, mode="allow", cfg=self.cfg)
            prompt = step["prompt"]
            if "{prev_result}" in prompt:
                prompt = prompt.replace("{prev_result}", prev_result[:3000])
            if step.get("context"):
                prompt = f"{step['context']}\n\n{prompt}"

            result = agent.run(prompt)
            outputs.append(result)
            prev_result = result

        return outputs

    # ── Fan-out Mode ──

    def fan_out(self, tasks: list[dict], max_workers: int = 3) -> list[dict]:
        """
        Fan-out mode: run N independent tasks in parallel.

        tasks: [{id, goal, context}]
        max_workers: concurrent agents
        """
        return self.supervisor("Fan-out parallel tasks", tasks, max_workers)["results"]

    # ── Agent Pool (reusable workers) ──

    class AgentPool:
        """Pool of pre-initialized agents for quick dispatch."""

        def __init__(self, cwd: Path, cfg: Config, size: int = 3):
            self.cwd = cwd
            self.cfg = cfg
            self.size = size
            self._agents: list[Agent] = []
            self._lock = threading.Lock()
            self._init_pool()

        def _init_pool(self):
            """Pre-initialize agents."""
            for _ in range(self.size):
                try:
                    agent = Agent(cwd=self.cwd, mode="allow", cfg=self.cfg)
                    self._agents.append(agent)
                except Exception:
                    pass

        def acquire(self) -> Agent | None:
            """Get an available agent from the pool."""
            with self._lock:
                if self._agents:
                    return self._agents.pop(0)
            return None

        def release(self, agent: Agent):
            """Return an agent to the pool."""
            with self._lock:
                if len(self._agents) < self.size:
                    self._agents.append(agent)

        def execute(self, task: str) -> dict:
            """Acquire an agent, run a task, release it."""
            agent = self.acquire()
            if not agent:
                return {"status": "error", "result": "No agent available"}
            try:
                result = agent.run(task)
                return {"status": "completed", "result": result}
            except Exception as e:
                return {"status": "error", "result": str(e)}
            finally:
                self.release(agent)
