"""
Uta v7 — Session Restore Service

Save and restore TUI sessions: open files, cursor position,
chat history, diagnostics. Auto-save every 5 minutes.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Optional


class SessionState:
    """Snapshot of TUI session state."""

    def __init__(self):
        self.open_files: list[str] = []
        self.active_file: str = ""
        self.cursor_line: int = 1
        self.cursor_col: int = 1
        self.chat_history: list[dict] = []
        self.diagnostics: list[dict] = []
        self.sidebar_visible: bool = True
        self.bottom_visible: bool = True
        self.active_tab: str = "chat-tab"
        self.vim_mode: str = "INSERT"
        self.timestamp: float = time.time()

    def to_dict(self) -> dict:
        return {
            "open_files": self.open_files,
            "active_file": self.active_file,
            "cursor_line": self.cursor_line,
            "cursor_col": self.cursor_col,
            "chat_history": self.chat_history[-50:],  # Last 50 messages
            "diagnostics": self.diagnostics[:100],    # Last 100 diag
            "sidebar_visible": self.sidebar_visible,
            "bottom_visible": self.bottom_visible,
            "active_tab": self.active_tab,
            "vim_mode": self.vim_mode,
            "timestamp": self.timestamp,
            "date": datetime.fromtimestamp(self.timestamp).isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> SessionState:
        state = cls()
        state.open_files = data.get("open_files", [])
        state.active_file = data.get("active_file", "")
        state.cursor_line = data.get("cursor_line", 1)
        state.cursor_col = data.get("cursor_col", 1)
        state.chat_history = data.get("chat_history", [])
        state.diagnostics = data.get("diagnostics", [])
        state.sidebar_visible = data.get("sidebar_visible", True)
        state.bottom_visible = data.get("bottom_visible", True)
        state.active_tab = data.get("active_tab", "chat-tab")
        state.vim_mode = data.get("vim_mode", "INSERT")
        state.timestamp = data.get("timestamp", time.time())
        return state


class SessionManager:
    """Manage session save/restore with multiple slots."""

    SESSION_DIR = Path.home() / ".uta" / "sessions"

    def __init__(self):
        self.SESSION_DIR.mkdir(parents=True, exist_ok=True)
        self._current_slot = "default"
        self._autosave_timer = 0
        self._autosave_interval = 300  # 5 minutes

    def save(self, state: SessionState, slot: str = "") -> str:
        """Save session state to a slot."""
        slot = slot or self._current_slot
        # Sanitize slot name
        safe_name = "".join(c for c in slot if c.isalnum() or c in "-_")
        if not safe_name:
            safe_name = "default"

        path = self.SESSION_DIR / f"{safe_name}.json"
        path.write_text(json.dumps(state.to_dict(), indent=2))
        self._current_slot = safe_name
        return str(path)

    def load(self, slot: str = "") -> Optional[SessionState]:
        """Load session state from a slot."""
        slot = slot or self._current_slot
        path = self.SESSION_DIR / f"{slot}.json"
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text())
            return SessionState.from_dict(data)
        except Exception:
            return None

    def list_slots(self) -> list[dict]:
        """List all available session slots with metadata."""
        slots = []
        for path in sorted(self.SESSION_DIR.glob("*.json")):
            try:
                data = json.loads(path.read_text())
                slots.append({
                    "name": path.stem,
                    "date": data.get("date", ""),
                    "files": len(data.get("open_files", [])),
                    "messages": len(data.get("chat_history", [])),
                    "file": data.get("active_file", ""),
                })
            except Exception:
                slots.append({
                    "name": path.stem,
                    "date": "(corrupt)",
                    "files": 0,
                    "messages": 0,
                    "file": "",
                })
        return slots

    def delete(self, slot: str) -> bool:
        """Delete a session slot."""
        path = self.SESSION_DIR / f"{slot}.json"
        if path.exists():
            path.unlink()
            return True
        return False

    def should_autosave(self) -> bool:
        """Check if autosave should trigger."""
        now = time.time()
        if now - self._autosave_timer >= self._autosave_interval:
            self._autosave_timer = now
            return True
        return False

    def get_autosave_state(self, app) -> SessionState:
        """Capture current app state for autosave."""
        state = SessionState()

        try:
            from tui.editor_pane import EditorPane
            editor = app.query_one("#editor-pane", EditorPane)
            if hasattr(editor, 'current_file') and editor.current_file:
                state.active_file = editor.current_file
            if hasattr(editor, 'open_files'):
                state.open_files = list(editor.open_files)
        except Exception:
            pass

        try:
            state.sidebar_visible = app._sidebar_visible
            state.bottom_visible = app._bottom_visible
        except Exception:
            pass

        try:
            from tui.chat_pane import ChatPane
            chat = app.query_one("#chat-pane", ChatPane)
            if hasattr(chat, 'messages'):
                state.chat_history = [
                    {"sender": m.sender, "content": m.content}
                    for m in getattr(chat, 'messages', [])
                ][-50:]
        except Exception:
            pass

        try:
            tabs = app.query_one("#tabs")
            state.active_tab = tabs.active
        except Exception:
            pass

        return state


# Tests
if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        # Override session dir for testing
        SessionManager.SESSION_DIR = Path(tmp) / "sessions"

        mgr = SessionManager()
        state = SessionState()
        state.active_file = "/test/file.py"
        state.open_files = ["/test/file.py", "/test/other.py"]
        state.cursor_line = 42
        state.chat_history = [
            {"sender": "user", "content": "hello"},
            {"sender": "assistant", "content": "hi"},
        ]

        # Save
        path = mgr.save(state, "test-slot")
        assert Path(path).exists()

        # Load
        loaded = mgr.load("test-slot")
        assert loaded is not None
        assert loaded.active_file == "/test/file.py"
        assert loaded.cursor_line == 42
        assert len(loaded.chat_history) == 2
        assert len(loaded.open_files) == 2

        # List
        slots = mgr.list_slots()
        assert len(slots) == 1
        assert slots[0]["name"] == "test-slot"
        assert slots[0]["files"] == 2

        # Delete
        assert mgr.delete("test-slot")
        assert mgr.load("test-slot") is None

        # Autosave timing
        assert mgr.should_autosave()  # First time
        assert not mgr.should_autosave()  # Too soon

        print("✅ session.py all tests passed!")
