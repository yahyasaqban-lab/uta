"""Uta — AutoDream: Background memory consolidation.

Runs automatically in the background when:
  1. At least `min_hours` have passed since last consolidation
  2. At least `min_sessions` have accumulated since last consolidation

Consolidates daily memory notes into the curated long-term memory file.
Uses a forked agent to run the /dream prompt without interrupting the user.

Inspired by Hermes Agent's autoDream service.
"""

import json, time
from datetime import datetime, timedelta
from pathlib import Path

# ── Defaults ──
DEFAULT_MIN_HOURS = 6       # Don't consolidate more than once per 6h
DEFAULT_MIN_SESSIONS = 5    # Wait until 5 sessions have accumulated

UTA_DIR = Path.home() / ".uta"
DREAM_STATE_PATH = UTA_DIR / "auto_dream_state.json"
MEMORY_DIR = UTA_DIR / "memory"
LTM_FILE = UTA_DIR / "memory.md"


class AutoDream:
    """Background memory consolidation controller.

    State persisted to ~/.uta/auto_dream_state.json so it survives
    daemon restarts.
    """

    def __init__(
        self,
        forked_agent,
        memory,
        min_hours: int = DEFAULT_MIN_HOURS,
        min_sessions: int = DEFAULT_MIN_SESSIONS,
    ):
        self.forked = forked_agent
        self.memory = memory
        self.min_hours = min_hours
        self.min_sessions = min_sessions
        self._state = self._load_state()
        self._ensure_ltm()

    # ── Public API ──

    def should_consolidate(self) -> bool:
        """Check if conditions are met for consolidation."""
        gates = self._check_gates()
        return all(gates.values())

    def gate_status(self) -> dict:
        """Get detailed gate status (for debugging / status display)."""
        return self._check_gates()

    def consolidate(self) -> str:
        """Run consolidation NOW using forked agent.

        Returns a task ID for polling, or a status string.
        """
        if not self.should_consolidate():
            gates = self.gate_status()
            reasons = [k for k, v in gates.items() if not v]
            return f"⏳ Skipping: {', '.join(reasons)}"

        # Build the dream prompt from recent memory
        recent = self.memory.recent(days=7)
        ltm = self.memory.ltm_read()

        dream_prompt = f"""You are a memory consolidation agent.

Your job is to review recent session notes and update the long-term memory file.

## Recent Sessions (last 7 days)

{recent[:3000]}

## Current Long-Term Memory

{ltm[:2000]}

## Instructions
1. Review the recent sessions for important decisions, lessons, insights, or facts.
2. Write a consolidated summary of what should be remembered long-term.
3. Format as markdown with clear sections.
4. Do NOT repeat information already well-covered in long-term memory.
5. Focus on NEW information that is durable (not transient task state).
"""

        task_id = self.forked.run(dream_prompt, timeout=180)

        # Update state
        self._state["last_consolidated"] = datetime.now().isoformat()
        self._state["current_session_count"] = 0
        self._state["last_task_id"] = task_id
        self._save_state()

        return task_id

    def check_result(self) -> str | None:
        """Check if last consolidation task completed."""
        task_id = self._state.get("last_task_id")
        if not task_id:
            return None
        result = self.forked.poll(task_id)
        if result:
            # Save consolidation output to LTM
            self._append_to_ltm(result)
            self._state["last_result"] = result[:500]
            self._save_state()
            return result
        return None

    def tick(self) -> str | None:
        """Called on each heartbeat. Runs consolidation if conditions met.

        Returns status message or None.
        """
        # First check if a task is still running
        task_id = self._state.get("last_task_id")
        if task_id:
            result = self.forked.poll(task_id)
            if result:
                self._append_to_ltm(result)
                self._state["last_result"] = result[:500]
                self._state["last_task_id"] = None
                self._save_state()
                return f"🧠 AutoDream: memory consolidated"
            return None  # Still running

        # Check if we should start a new consolidation
        if self.should_consolidate():
            tid = self.consolidate()
            return f"🧠 AutoDream: consolidating (task {tid})"

        return None

    def record_session(self):
        """Call this after each agent task completes to increment session count."""
        self._state["current_session_count"] = (
            self._state.get("current_session_count", 0) + 1
        )
        self._state["last_session"] = datetime.now().isoformat()
        self._save_state()

    # ── Internal ──

    def _check_gates(self) -> dict:
        """Check all consolidation gates."""
        now = datetime.now()
        gates = {}

        # Time gate: enough hours since last consolidation?
        last = self._state.get("last_consolidated")
        if last:
            last_dt = datetime.fromisoformat(last)
            hours_since = (now - last_dt).total_seconds() / 3600
            gates["time_gate"] = hours_since >= self.min_hours
            gates["hours_since_last"] = round(hours_since, 1)
        else:
            gates["time_gate"] = True
            gates["hours_since_last"] = None

        # Sessions gate: enough sessions accumulated?
        count = self._state.get("current_session_count", 0)
        gates["sessions_gate"] = count >= self.min_sessions
        gates["session_count"] = count

        # LTM exists gate
        gates["ltm_exists"] = LTM_FILE.exists()

        return gates

    def _append_to_ltm(self, content: str):
        """Append consolidation result to long-term memory."""
        if not content or content.startswith("Error"):
            return
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        header = f"\n\n---\n\n## Auto-Consolidated ({timestamp})\n\n"
        try:
            with open(LTM_FILE, "a") as f:
                f.write(header + content.strip() + "\n")
        except Exception:
            pass

    def _ensure_ltm(self):
        """Ensure the LTM file exists."""
        if not LTM_FILE.exists():
            LTM_FILE.write_text(
                "# Uta Memory — Long-Term\n\n"
                "Auto-consolidated memories across sessions.\n"
                f"*Created {datetime.now().strftime('%Y-%m-%d')}*\n"
            )

    def _load_state(self) -> dict:
        try:
            if DREAM_STATE_PATH.exists():
                return json.loads(DREAM_STATE_PATH.read_text())
        except Exception:
            pass
        return {
            "last_consolidated": None,
            "current_session_count": 0,
            "last_session": None,
            "last_task_id": None,
            "last_result": None,
        }

    def _save_state(self):
        DREAM_STATE_PATH.write_text(json.dumps(self._state, indent=2))
