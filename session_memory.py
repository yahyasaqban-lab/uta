"""Uta — Session Memory: Auto note-taking during conversations.

Runs periodically in the background using a forked subagent to extract
key information from the current conversation without interrupting the
main flow.

Writes structured notes to ~/.uta/forked/session-memory/YYYY-MM-DD.md.

Inspired by Hermes Agent's SessionMemory service.
"""

import json
from datetime import datetime
from pathlib import Path

UTA_DIR = Path.home() / ".uta"
SESSION_MEM_DIR = UTA_DIR / "forked" / "session-memory"
SESSION_MEM_DIR.mkdir(parents=True, exist_ok=True)

STATE_PATH = UTA_DIR / "session_memory_state.json"

DEFAULT_INTERVAL_SECONDS = 120  # Extract notes every 2 minutes of conversation
DEFAULT_MIN_MESSAGES = 3        # Wait for at least 3 exchanges before first extract


class SessionMemory:
    """Auto note-taking that runs during conversations.

    Captures decisions, code changes, and key facts as they happen.
    """

    def __init__(self, forked_agent, memory, interval: int = DEFAULT_INTERVAL_SECONDS):
        self.forked = forked_agent
        self.memory = memory
        self.interval = interval
        self._state = self._load_state()
        self._message_count = 0

    # ── Public API ──

    def record_exchange(self, user_message: str, assistant_response: str):
        """Record a user↔assistant exchange. Tracks when to extract notes."""
        self._message_count += 1

        # Save transcript snippet for context
        today = datetime.now().strftime("%Y-%m-%d")
        transcript_file = SESSION_MEM_DIR / f"transcript-{today}.log"
        with open(transcript_file, "a") as f:
            f.write(f"\n## Exchange {self._message_count}\n")
            f.write(f"**User:** {user_message[:500]}\n")
            f.write(f"**Uta:** {assistant_response[:500]}\n")
            f.write(f"---\n")

        # Update state
        self._state["last_exchange_at"] = datetime.now().isoformat()
        self._state["total_exchanges"] = self._message_count
        self._save_state()

    def should_extract(self) -> bool:
        """Check if it's time to extract notes."""
        # Need minimum messages
        if self._message_count < DEFAULT_MIN_MESSAGES:
            return False

        # Check interval since last extraction
        last = self._state.get("last_extract_at")
        if last:
            last_dt = datetime.fromisoformat(last)
            elapsed = (datetime.now() - last_dt).total_seconds()
            if elapsed < self.interval:
                return False

        return True

    def extract(self, context_snippet: str = "") -> str | None:
        """Run extraction using forked agent. Returns task_id or None."""
        if not self.should_extract():
            return None

        # Gather context for the extraction prompt
        today = datetime.now().strftime("%Y-%m-%d")
        transcript_file = SESSION_MEM_DIR / f"transcript-{today}.log"
        transcript = ""
        if transcript_file.exists():
            transcript = transcript_file.read_text()[-3000:]  # Last 3K chars

        extract_prompt = f"""You are a session memory extractor.

Review the following conversation transcript and extract key information:

## Transcript (latest)
{transcript[:2500]}

## Current Date
{today}

## Instructions
Extract and organize:
1. **Decisions made** — What was decided and why
2. **Code changes** — What files were modified and how
3. **Key facts learned** — About the project, tools, or environment
4. **Open questions** — Things still unresolved
5. **Next steps** — What was planned or agreed

Write concise bullet-point notes. Omit social pleasantries and greetings.
Focus on information that will be useful in the next session.
"""

        task_id = self.forked.run(extract_prompt, timeout=60)
        self._state["last_extract_at"] = datetime.now().isoformat()
        self._state["last_task_id"] = task_id
        self._save_state()
        return task_id

    def check_result(self) -> str | None:
        """Check if the last extraction completed. Returns notes or None."""
        task_id = self._state.get("last_task_id")
        if not task_id:
            return None
        result = self.forked.poll(task_id)
        if result:
            # Save to daily notes
            today = datetime.now().strftime("%Y-%m-%d")
            notes_file = SESSION_MEM_DIR / f"{today}.md"
            timestamp = datetime.now().strftime("%H:%M")
            with open(notes_file, "a") as f:
                f.write(f"\n\n## Session Notes ({timestamp})\n\n")
                f.write(result.strip() + "\n")

            # Also save to memory system
            self.memory.note(f"[Session] {result[:200].strip()}...")

            self._state["last_result"] = result[:500]
            self._state["last_task_id"] = None
            self._save_state()
            return result
        return None

    def tick(self, user_message: str, assistant_response: str) -> str | None:
        """Called after each exchange. Returns status or None."""
        self.record_exchange(user_message, assistant_response)

        # Check if previous extraction is done
        result = self.check_result()
        if result:
            return f"📝 Session notes updated"

        # Check if we should start a new extraction
        task_id = self.extract()
        if task_id:
            return f"📝 Extracting session notes (task {task_id})"

        return None

    def today_notes(self) -> str:
        """Read today's extracted notes."""
        today = datetime.now().strftime("%Y-%m-%d")
        notes_file = SESSION_MEM_DIR / f"{today}.md"
        if notes_file.exists():
            return notes_file.read_text()
        return "No notes for today yet."

    # ── Internal ──

    def _load_state(self) -> dict:
        try:
            if STATE_PATH.exists():
                return json.loads(STATE_PATH.read_text())
        except Exception:
            pass
        return {
            "last_extract_at": None,
            "total_exchanges": 0,
            "last_exchange_at": None,
            "last_task_id": None,
            "last_result": None,
        }

    def _save_state(self):
        STATE_PATH.write_text(json.dumps(self._state, indent=2))
