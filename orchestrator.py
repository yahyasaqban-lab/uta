"""Uta — Multi-agent orchestrator.

Spawns, supervises, and merges results from multiple agents.
Supports:
- Supervisor pattern: one agent supervises N workers
- Pipeline: chains of agents passing results
- Fan-out: parallel independent tasks
- Result merging with conflict resolution
"""

import copy, json, re, sys, threading, time, uuid
from datetime import datetime
from pathlib import Path

# Add parent to path
UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from core import Agent
from config import Config
from task_queue import TaskQueue

_VALID_VERDICTS = {"ship", "needs_work", "blocked"}
_VALID_SEVERITIES = {"blocker", "major", "minor"}


def parse_judge_json(text: str, *, round_num: int, model: str, self_judged: bool = False) -> dict:
    """Parse structured JSON judge verdict (compatible with hayula-agents/.hayula/judge_round_N.json).
    Fails closed ('needs_work') if the judge returns unparseable text."""
    raw = (text or "").strip()
    cand = raw
    fence = re.search(r"```(?:json)?\s*(.*?)```", raw, re.DOTALL)
    if fence:
        cand = fence.group(1).strip()
    start, end = cand.find("{"), cand.rfind("}")
    data = None
    if start >= 0 and end > start:
        try:
            parsed = json.loads(cand[start : end + 1])
            if isinstance(parsed, dict):
                data = parsed
        except json.JSONDecodeError:
            data = None

    if data is None:
        return {
            "round": round_num,
            "model": model,
            "verdict": "needs_work",
            "summary": "Judge response was not valid JSON; failing closed.",
            "findings": [{
                "id": "F1",
                "severity": "major",
                "area": "spec",
                "file": "",
                "issue": "Judge returned unstructured text instead of a JSON verdict.",
                "fix": "Re-run judge with a stronger model.",
                "triage": "open",
                "reason": "",
            }],
            "self_judged": self_judged,
        }

    verdict = str(data.get("verdict") or "needs_work").strip().lower()
    if verdict not in _VALID_VERDICTS:
        verdict = "needs_work"
    findings = []
    for idx, item in enumerate(data.get("findings") or [], start=1):
        if not isinstance(item, dict) or not str(item.get("issue") or "").strip():
            continue
        sev = str(item.get("severity") or "minor").strip().lower()
        if sev not in _VALID_SEVERITIES:
            sev = "minor"
        findings.append({
            "id": str(item.get("id") or f"F{idx}").strip(),
            "severity": sev,
            "area": str(item.get("area") or "code").strip().lower(),
            "file": str(item.get("file") or "").strip(),
            "issue": str(item.get("issue") or "").strip(),
            "fix": str(item.get("fix") or "").strip(),
            "triage": str(item.get("triage") or "open").strip().lower(),
            "reason": str(item.get("reason") or "").strip(),
        })

    if verdict == "ship" and any(f["severity"] in ("blocker", "major") and f["triage"] == "open" for f in findings):
        verdict = "needs_work"

    return {
        "round": round_num,
        "model": model,
        "verdict": verdict,
        "summary": str(data.get("summary") or f"Judge verdict: {verdict}").strip(),
        "findings": findings,
        "self_judged": self_judged,
    }


class Orchestra:
    """
    Orchestrator for multi-agent workflows.

    Modes:
    - supervisor: one OrchestratorAgent delegates to N WorkerAgents, reviews results
    - pipeline: agents run in sequence, output of one feeds next
    - fan_out: N agents run in parallel on the same or different tasks
    - judge: fresh-context adversarial review (optionally on a different provider/model)
    - build_and_judge: builder runs task, then cross-model judge reviews & triggers fix rounds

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

    # ── Cross-Model Adversarial Judge Mode ──

    def _make_judge_config(self, judge_provider: str | None = None, judge_model: str | None = None,
                           judge_base_url: str | None = None) -> tuple[Config, bool]:
        jcfg = copy.deepcopy(self.cfg)
        if judge_provider:
            jcfg.settings["provider"] = judge_provider
        if judge_model:
            jcfg.settings["model"] = judge_model
        if judge_base_url:
            jcfg.settings["base_url"] = judge_base_url
        same = (
            jcfg.settings.get("provider") == self.cfg.settings.get("provider")
            and jcfg.settings.get("model") == self.cfg.settings.get("model")
        )
        return jcfg, same

    def judge(
        self,
        task: str,
        builder_summary: str = "",
        *,
        judge_provider: str | None = None,
        judge_model: str | None = None,
        judge_base_url: str | None = None,
        round_num: int = 1,
        prior_rounds: list[dict] | None = None,
        agent_factory=None,
    ) -> dict:
        """Run one fresh-context adversarial review round (read-only mode='deny')."""
        jcfg, self_judged = self._make_judge_config(judge_provider, judge_model, judge_base_url)
        reviewer = agent_factory(jcfg) if agent_factory else Agent(cwd=self.cwd, mode="deny", cfg=jcfg)
        model_label = f"{getattr(reviewer, 'provider', jcfg.settings.get('provider'))}/{getattr(reviewer, 'model', jcfg.settings.get('model'))}"

        ledger_path = Path(self.cwd) / "verify" / "ledger.tsv"
        ledger_snippet = ledger_path.read_text(encoding="utf-8", errors="replace")[:3000] if ledger_path.is_file() else "(no verify/ledger.tsv)"
        prior_text = ""
        if prior_rounds:
            prior_text = f"\n\nPrior judge rounds:\n{json.dumps(prior_rounds, ensure_ascii=False, indent=2)[:4000]}"

        prompt = (
            "You are an independent, adversarial technical reviewer (Judge). "
            "Inspect workspace files carefully (read-only) — do not trust the builder's summary blindly.\n\n"
            f"ORIGINAL TASK:\n{task}\n\n"
            f"BUILDER SUMMARY:\n{builder_summary[:3000]}\n\n"
            f"VERIFICATION LEDGER:\n{ledger_snippet}{prior_text}\n\n"
            "Return ONLY a JSON object with keys: "
            '{"verdict": "ship"|"needs_work"|"blocked", "summary": "...", '
            '"findings": [{"id": "F1", "severity": "blocker"|"major"|"minor", "area": "code|tests|ux|security|spec", '
            '"file": "...", "issue": "...", "fix": "...", "triage": "open"}]}'
        )
        raw = reviewer.run(prompt)
        verdict = parse_judge_json(raw, round_num=round_num, model=model_label, self_judged=self_judged)

        out_dir = Path(self.cwd) / ".hayula"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"judge_round_{round_num}.json").write_text(
            json.dumps(verdict, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return verdict

    def build_and_judge(
        self,
        task: str,
        *,
        judge_provider: str | None = None,
        judge_model: str | None = None,
        judge_base_url: str | None = None,
        rounds: int = 1,
        builder_factory=None,
        judge_factory=None,
    ) -> dict:
        """Build with primary model, then run 1..N fresh-context adversarial judge & fix rounds."""
        builder = builder_factory(self.cfg) if builder_factory else Agent(cwd=self.cwd, mode="allow", cfg=self.cfg)
        builder_output = builder.run(task)
        judge_rounds: list[dict] = []
        max_rounds = max(1, int(rounds or 1))

        for rnum in range(1, max_rounds + 1):
            verdict = self.judge(
                task,
                builder_output,
                judge_provider=judge_provider,
                judge_model=judge_model,
                judge_base_url=judge_base_url,
                round_num=rnum,
                prior_rounds=judge_rounds,
                agent_factory=judge_factory,
            )
            judge_rounds.append(verdict)
            severe = [f for f in verdict["findings"] if f["severity"] in ("blocker", "major") and f["triage"] == "open"]
            if verdict["verdict"] == "ship" and not severe:
                break
            if rnum < max_rounds:
                issues = "\n".join(f"- [{f['id']} {f['severity']}] {f['file']}: {f['issue']} -> {f['fix']}" for f in (severe or verdict["findings"]))
                fix_prompt = (
                    f"Judge round {rnum} ({verdict['model']}) returned '{verdict['verdict']}': {verdict['summary']}\n"
                    f"Fix these findings and verify:\n{issues}"
                )
                builder_output = builder.run(fix_prompt)

        final_verdict = judge_rounds[-1]["verdict"] if judge_rounds else "needs_work"
        return {
            "task": task,
            "verdict": final_verdict,
            "builder_result": builder_output,
            "judge_rounds": judge_rounds,
        }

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
