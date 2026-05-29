"""Uta — Magic Docs: Self-updating documentation.

When a markdown file is opened/read that contains a special header:
  # MAGIC DOC: <title>

Uta automatically maintains it in the background, updating the document
with new learnings from the conversation.

MAGIC DOC headers give consent — files without them are never touched.

Inspired by Hermes Agent's MagicDocs service.
"""

import json, re, time
from datetime import datetime
from pathlib import Path

UTA_DIR = Path.home() / ".uta"
MAGIC_DIR = UTA_DIR / "forked" / "magic-docs"
MAGIC_DIR.mkdir(parents=True, exist_ok=True)

STATE_PATH = UTA_DIR / "magic_docs_state.json"
REGISTERED_PATH = MAGIC_DIR / "registered.json"

# Pattern to detect MAGIC DOC headers
MAGIC_DOC_PATTERN = re.compile(r"#\s*MAGIC\s+DOC\s*:\s*(.+)$", re.MULTILINE | re.IGNORECASE)

DEFAULT_UPDATE_INTERVAL = 300  # 5 minutes between doc updates


class MagicDocs:
    """Self-updating documentation system.

    Watches registered files (those with "# MAGIC DOC: title" header)
    and auto-updates them with new learnings from the conversation.
    """

    def __init__(self, forked_agent, memory, interval: int = DEFAULT_UPDATE_INTERVAL):
        self.forked = forked_agent
        self.memory = memory
        self.interval = interval
        self._state = self._load_state()
        self._registered = self._load_registered()
        self._recent_context: list[str] = []

    # ── Public API ──

    def register_file(self, path: str | Path) -> dict | None:
        """Register a file for magic doc updates.

        Scans the file for MAGIC DOC headers and registers it.
        Returns metadata about the registration, or None if no header found.
        """
        path = Path(path)
        if not path.exists():
            return None

        content = path.read_text()
        match = MAGIC_DOC_PATTERN.search(content)
        if not match:
            return None

        title = match.group(1).strip()
        rel_path = str(path.resolve())

        entry = {
            "title": title,
            "path": rel_path,
            "registered_at": datetime.now().isoformat(),
            "last_updated": None,
            "update_count": 0,
        }

        self._registered[rel_path] = entry
        self._save_registered()
        return entry

    def scan_for_magic_docs(self, directory: str | Path) -> list[dict]:
        """Recursively scan a directory for MAGIC DOC files."""
        directory = Path(directory)
        found = []
        for md_file in directory.rglob("*.md"):
            entry = self.register_file(md_file)
            if entry:
                found.append(entry)
        return found

    def add_context(self, context: str):
        """Feed context from the conversation for doc updates."""
        self._recent_context.append(context)
        # Keep only last 10 context snippets
        if len(self._recent_context) > 10:
            self._recent_context = self._recent_context[-10:]

    def should_update(self, file_path: str) -> bool:
        """Check if a magic doc is due for update."""
        entry = self._registered.get(file_path)
        if not entry:
            return False

        last = entry.get("last_updated")
        if not last:
            return True  # Never updated

        last_dt = datetime.fromisoformat(last)
        elapsed = (datetime.now() - last_dt).total_seconds()
        return elapsed >= self.interval

    def update(self, file_path: str) -> str | None:
        """Update a magic doc using forked agent. Returns task_id or None."""
        entry = self._registered.get(file_path)
        if not entry:
            return None

        if not self.should_update(file_path):
            return None

        path = Path(file_path)
        if not path.exists():
            return None

        current_content = path.read_text()
        context_text = "\n".join(self._recent_context[-5:])

        update_prompt = f"""You are a documentation maintenance agent.

Your job is to update a MAGIC DOC file with new information from the conversation.

## Document: {entry['title']}
## Path: {file_path}

## Current Content

{current_content[:3000]}

## Recent Context (new learnings)

{context_text[:2000]}

## Instructions
1. Review the current document content.
2. Review the recent context for NEW information relevant to this document.
3. Update the document by adding new sections or expanding existing ones.
4. Do NOT remove existing content unless it's clearly wrong.
5. Add a note at the bottom: "*Auto-updated {datetime.now().strftime('%Y-%m-%d %H:%M')}*"
6. Return the COMPLETE updated document content.
"""

        task_id = self.forked.run(update_prompt, timeout=120)
        self._state["last_task_id"] = task_id
        self._state["last_target"] = file_path
        self._save_state()
        return task_id

    def check_updates(self) -> str | None:
        """Check if any in-progress doc update completed."""
        task_id = self._state.get("last_task_id")
        target = self._state.get("last_target")
        if not task_id or not target:
            return None

        result = self.forked.poll(task_id)
        if not result:
            return None

        # Apply update to the file
        if not result.startswith("Error"):
            try:
                path = Path(target)
                path.write_text(result)
                entry = self._registered.get(target, {})
                entry["last_updated"] = datetime.now().isoformat()
                entry["update_count"] = entry.get("update_count", 0) + 1
                self._save_registered()
            except Exception as e:
                return f"⚠️ Magic Docs: failed to write update ({e})"
        else:
            return f"⚠️ Magic Docs: update failed"

        self._state["last_task_id"] = None
        self._state["last_target"] = None
        self._save_state()
        return f"📖 Magic Doc updated: {Path(target).name}"

    def tick(self) -> str | None:
        """Called on each heartbeat. Updates any due magic docs."""
        # Check if an in-progress update completed
        result = self.check_updates()
        if result:
            return result

        # Find docs due for update
        for file_path, entry in self._registered.items():
            if self.should_update(file_path):
                # Only update 1 per tick
                tid = self.update(file_path)
                if tid:
                    return f"📖 Updating Magic Doc: {entry['title']} (task {tid})"

        return None

    def list_registered(self) -> list[dict]:
        """List all registered magic docs with status."""
        results = []
        for path, entry in self._registered.items():
            results.append({
                "title": entry["title"],
                "file": path,
                "last_updated": entry.get("last_updated", "never"),
                "updates": entry.get("update_count", 0),
            })
        return results

    # ── Internal ──

    def _load_state(self) -> dict:
        try:
            if STATE_PATH.exists():
                return json.loads(STATE_PATH.read_text())
        except Exception:
            pass
        return {"last_task_id": None, "last_target": None, "scan_count": 0}

    def _save_state(self):
        STATE_PATH.write_text(json.dumps(self._state, indent=2))

    def _load_registered(self) -> dict:
        try:
            if REGISTERED_PATH.exists():
                return json.loads(REGISTERED_PATH.read_text())
        except Exception:
            pass
        return {}

    def _save_registered(self):
        REGISTERED_PATH.write_text(json.dumps(self._registered, indent=2))
