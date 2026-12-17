"""Uta — Persistent memory system.

Stores session notes across invocations.
Uses daily markdown files + a curated long-term memory file.
Similar to OpenClaw/AGENTS.md pattern.

Structure:
  ~/.uta/memory/YYYY-MM-DD.md   — daily notes
  ~/.uta/memory.md               — curated long-term memory
"""

import json
from datetime import date
from pathlib import Path


class Memory:
    def __init__(self, cfg):
        from config import UTA_DIR
        mem_dir_rel = cfg.get("memory_dir", ".uta/memory")
        mem_dir = Path(mem_dir_rel)
        if not mem_dir.is_absolute():
            mem_dir = UTA_DIR / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        self.mem_dir = mem_dir

        # Long-term memory file
        self.ltm_file = UTA_DIR / "memory.md"
        if not self.ltm_file.exists():
            self.ltm_file.write_text("# Uta Memory\n\nPersistent notes across sessions.\n")

    def note(self, content: str) -> str:
        """Save a note to today's memory file."""
        today = date.today()
        f = self.mem_dir / f"{today.isoformat()}.md"
        with open(f, "a") as fp:
            fp.write(f"- {content}\n")
        return f"Saved to {f.name}"

    def today(self) -> str:
        """Read today's memory file."""
        today = date.today()
        f = self.mem_dir / f"{today.isoformat()}.md"
        if not f.exists():
            return f"No notes for {today.isoformat()}"
        return f.read_text()[:3000]

    def recent(self, days: int = 7) -> str:
        """Read recent days of memory."""
        from datetime import timedelta
        results = []
        for i in range(days):
            d = date.today() - timedelta(days=i)
            f = self.mem_dir / f"{d.isoformat()}.md"
            if f.exists():
                content = f.read_text()[:500]
                if content.strip():
                    results.append(f"## {d.isoformat()}\n{content}")
        return "\n\n".join(results[:5]) or "No recent notes."

    def ltm_read(self) -> str:
        """Read long-term memory."""
        return self.ltm_file.read_text()[:3000]

    def ltm_write(self, content: str) -> str:
        """Append to long-term memory."""
        with open(self.ltm_file, "a") as f:
            f.write(f"\n\n---\n\n{content}")
        return "Long-term memory updated"
