"""Uta v6 — TUI: Status Bar

Bottom status bar showing model, file, mode, and diagnostics info.
"""

from __future__ import annotations

from textual.widgets import Static
from textual.containers import Horizontal
from rich.text import Text


class UtaStatusBar(Horizontal):
    """Bottom status bar."""

    def compose(self):
        yield Static("🐉 Uta v6", id="sb-brand")
        yield Static("MODEL: —", id="sb-model")
        yield Static("MODE: chat", id="sb-mode")
        yield Static("FILE: —", id="sb-file")
        yield Static("", id="sb-pos")
        yield Static("Ctrl+Q quit", id="sb-hint")

    def set_model(self, model: str):
        self.query_one("#sb-model", Static).update(f"MODEL: {model}")

    def set_mode(self, mode: str):
        self.query_one("#sb-mode", Static).update(f"MODE: {mode}")

    def set_file(self, path: str):
        name = Path(path).name if path else "—"
        self.query_one("#sb-file", Static).update(f"FILE: {name}")

    def set_position(self, line: int, col: int):
        self.query_one("#sb-pos", Static).update(f"L{line}:C{col}")

    def update_status(self):
        pass  # Called when UI layout changes


from pathlib import Path
