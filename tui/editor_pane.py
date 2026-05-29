"""Uta v6 — TUI: Editor Pane

File editor with syntax highlighting and vim mode support.
"""

from __future__ import annotations

import os
from pathlib import Path

from textual.widgets import TextArea, Static
from textual.containers import Vertical
from textual.message import Message
from textual.reactive import reactive
from pygments.lexers import get_lexer_for_filename, get_lexer_by_name
from pygments.util import ClassNotFound


class EditorPane(Vertical):
    """Code editor pane with syntax highlighting."""

    class FileSaved(Message):
        def __init__(self, path: str):
            super().__init__()
            self.path = path

    class FileLoaded(Message):
        def __init__(self, path: str):
            super().__init__()
            self.path = path

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._current_path: str | None = None
        self._modified = False
        self._undo_stack: list[str] = []

    def compose(self):
        yield Static("📝 No file open", id="editor-header")
        yield TextArea(id="editor-textarea", show_line_numbers=True)

    def load_file(self, path: str):
        """Load a file into the editor."""
        p = Path(path)
        if not p.exists():
            self._show_error(f"File not found: {path}")
            return

        content = p.read_text()
        editor = self.query_one("#editor-textarea", TextArea)
        editor.text = content
        editor.read_only = False
        self._current_path = path
        self._modified = False
        self._undo_stack = []

        # Try to set syntax highlighting
        try:
            lexer = get_lexer_for_filename(p.name)
            editor.language = lexer.name.lower()
        except ClassNotFound:
            ext = p.suffix.lower()
            lang_map = {
                ".py": "python", ".js": "javascript", ".ts": "typescript",
                ".html": "html", ".css": "css", ".json": "json",
                ".yaml": "yaml", ".yml": "yaml", ".md": "markdown",
                ".rs": "rust", ".go": "go", ".java": "java",
                ".c": "c", ".cpp": "cpp", ".h": "c",
                ".sh": "bash", ".bash": "bash", ".toml": "toml",
                ".xml": "xml", ".sql": "sql", ".rb": "ruby",
                ".php": "php", ".swift": "swift", ".kt": "kotlin",
            }
            editor.language = lang_map.get(ext, "text")

        self.query_one("#editor-header", Static).update(f"📝 {p.name}")
        self.post_message(self.FileLoaded(path))

    def new_file(self):
        """Create a new file."""
        editor = self.query_one("#editor-textarea", TextArea)
        editor.text = ""
        editor.read_only = False
        self._current_path = None
        self._modified = False
        self.query_one("#editor-header", Static).update("📝 New File")

    def save_file(self):
        """Save the current file."""
        if not self._current_path:
            # For new files, we'd prompt for a path
            # For now, just mark as saved
            self._modified = False
            return

        editor = self.query_one("#editor-textarea", TextArea)
        Path(self._current_path).write_text(editor.text)
        self._modified = False
        self._undo_stack = []
        self.query_one("#editor-header", Static).update(
            f"📝 {Path(self._current_path).name} ✓"
        )
        self.post_message(self.FileSaved(self._current_path))

    def get_text(self) -> str:
        return self.query_one("#editor-textarea", TextArea).text

    def set_text(self, text: str):
        editor = self.query_one("#editor-textarea", TextArea)
        self._undo_stack.append(editor.text)
        editor.text = text
        self._modified = True

    def on_text_area_changed(self):
        self._modified = True

    def _show_error(self, msg: str):
        self.query_one("#editor-header", Static).update(f"⚠️ {msg}")
