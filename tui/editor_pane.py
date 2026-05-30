"""
Uta v6 — Editor Pane (Redesigned)

Code editor with syntax highlighting, file tabs, and vim mode support.
"""

from __future__ import annotations

import os
from pathlib import Path

from textual.widgets import TextArea, Static
from textual.containers import Horizontal, Vertical
from textual.message import Message
from pygments.util import ClassNotFound


class EditorTab(Horizontal):
    """A single editor tab showing filename."""

    def __init__(self, name: str, path: str, active: bool = False):
        super().__init__()
        self._name = name
        self._file_path = path
        self._is_active = active

    def compose(self):
        icon = "📝" if self._is_active else "📄"
        yield Static(f"{icon} {self._name}", id="et-label")


class EditorPane(Vertical):
    """Code editor pane with syntax highlighting and tab bar."""

    class FileSaved(Message):
        def __init__(self, path: str):
            super().__init__()
            self.path = path

    class FileLoaded(Message):
        def __init__(self, path: str):
            super().__init__()
            self.path = path

    LANG_MAP = {
        ".py": "python", ".js": "javascript", ".ts": "typescript",
        ".html": "html", ".css": "css", ".json": "json",
        ".yaml": "yaml", ".yml": "yaml", ".md": "markdown",
        ".rs": "rust", ".go": "go", ".java": "java",
        ".c": "c", ".cpp": "cpp", ".h": "c",
        ".sh": "bash", ".bash": "bash", ".toml": "toml",
        ".xml": "xml", ".sql": "sql", ".rb": "ruby",
        ".php": "php", ".swift": "swift", ".kt": "kotlin",
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._current_path: str | None = None
        self._modified = False
        self._tabs: list[str] = []
        self._undo_stack: list[str] = []

    def compose(self):
        yield Static("📝 No file open", id="editor-header")
        yield TextArea(id="editor-textarea", show_line_numbers=True)

    def load_file(self, path: str):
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

        # Set syntax highlighting
        lexer_name = self.LANG_MAP.get(p.suffix.lower(), "text")
        try:
            from pygments.lexers import get_lexer_for_filename
            lexer = get_lexer_for_filename(p.name)
            editor.language = lexer.name.lower()
        except (ClassNotFound, ImportError):
            editor.language = lexer_name

        self.query_one("#editor-header", Static).update(f"📝 {p.name}")
        self.post_message(self.FileLoaded(path))

    def new_file(self):
        editor = self.query_one("#editor-textarea", TextArea)
        editor.text = ""
        editor.read_only = False
        self._current_path = None
        self._modified = False
        self.query_one("#editor-header", Static).update("📝 New File")

    def save_file(self):
        if not self._current_path:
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
