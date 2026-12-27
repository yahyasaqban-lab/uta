"""Uta — Persistent memory system with deterministic MemoryGuard privacy gate.

Stores session notes across invocations.
Uses daily markdown files + a curated long-term memory file.
Follows the AGENTS.md pattern.

Structure:
  ~/.uta/memory/YYYY-MM-DD.md   — daily notes
  ~/.uta/memory.md               — curated long-term memory
"""

from datetime import date
from pathlib import Path
from typing import Any


class Memory:
    def __init__(self, cfg):
        from config import UTA_DIR
        from siyaq_bridge import load_memory_guard

        mem_dir_rel = cfg.get("memory_dir", ".uta/memory")
        mem_dir = Path(mem_dir_rel)
        if not mem_dir.is_absolute():
            mem_dir = UTA_DIR / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        self.mem_dir = mem_dir
        self.guard = load_memory_guard()

        # Long-term memory file
        self.ltm_file = UTA_DIR / "memory.md"
        if not self.ltm_file.exists():
            self.ltm_file.write_text("# Uta Memory\n\nPersistent notes across sessions.\n", encoding="utf-8")

    def note(self, content: str, *, enforce_guard: bool = True) -> str:
        """Save a note to today's memory file (blocked if sensitive credentials/PII detected)."""
        if enforce_guard:
            verdict = self.guard.check(content)
            if verdict["blocked"]:
                return f"Not saved: {verdict['reason']}"
        today = date.today()
        f = self.mem_dir / f"{today.isoformat()}.md"
        with open(f, "a", encoding="utf-8") as fp:
            fp.write(f"- {content}\n")
        return f"Saved to {f.name}"

    def today(self) -> str:
        """Read today's memory file."""
        today = date.today()
        f = self.mem_dir / f"{today.isoformat()}.md"
        if not f.exists():
            return f"No notes for {today.isoformat()}"
        return f.read_text(encoding="utf-8")[:3000]

    def recent(self, days: int = 7) -> str:
        """Read recent days of memory."""
        from datetime import timedelta
        results = []
        for i in range(days):
            d = date.today() - timedelta(days=i)
            f = self.mem_dir / f"{d.isoformat()}.md"
            if f.exists():
                content = f.read_text(encoding="utf-8")[:500]
                if content.strip():
                    results.append(f"## {d.isoformat()}\n{content}")
        return "\n\n".join(results[:5]) or "No recent notes."

    def ltm_read(self) -> str:
        """Read long-term memory."""
        return self.ltm_file.read_text(encoding="utf-8")[:3000]

    def ltm_write(self, content: str, *, enforce_guard: bool = True) -> str:
        """Append to long-term memory (blocked if sensitive credentials/PII detected)."""
        if enforce_guard:
            verdict = self.guard.check(content)
            if verdict["blocked"]:
                return f"Not saved: {verdict['reason']}"
        with open(self.ltm_file, "a", encoding="utf-8") as f:
            f.write(f"\n\n---\n\n{content}")
        return "Long-term memory updated"

    def audit(self) -> dict[str, Any]:
        """Audit daily notes and long-term memory into P0/P1/P2 findings without echoing secrets."""
        entries: list[dict[str, Any]] = []
        for md_file in sorted(self.mem_dir.glob("*.md")):
            for lineno, line in enumerate(md_file.read_text(encoding="utf-8").splitlines(), start=1):
                stripped = line.lstrip("-* ").strip()
                if stripped and not stripped.startswith("#"):
                    entries.append({"id": f"{md_file.name}:{lineno}", "text": stripped})
        if self.ltm_file.exists():
            for lineno, line in enumerate(self.ltm_file.read_text(encoding="utf-8").splitlines(), start=1):
                stripped = line.lstrip("-* ").strip()
                if stripped and not stripped.startswith("#") and stripped != "---":
                    entries.append({"id": f"{self.ltm_file.name}:{lineno}", "text": stripped})
        return self.guard.audit_entries(entries)
