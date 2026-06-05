"""
Uta v6 — Status Bar (Redesigned)

VSCode/Cursor-style status bar with sections:
[ branch ] [ model ] [ errors/warnings ] [ file ] [ Ln:Col ] [ encoding ]
"""

from __future__ import annotations

from pathlib import Path

from textual.widgets import Static
from textual.containers import Horizontal


class UtaStatusBar(Horizontal):
    """Bottom status bar — IDE style."""

    def compose(self):
        yield Static("🐉 Uta v6", id="sb-brand")
        yield Static("", id="sb-vim-mode")
        yield Static("", id="sb-branch")
        yield Static("", id="sb-model")
        yield Static("", id="sb-sep-1", classes="sep")
        yield Static("", id="sb-errors")
        yield Static("", id="sb-sep-2", classes="sep")
        yield Static("", id="sb-file")
        yield Static("", id="sb-sep-3", classes="sep")
        yield Static("Ln 1, Col 1", id="sb-pos")
        yield Static("", id="sb-sep-4", classes="sep")
        yield Static("UTF-8", id="sb-encoding")

    def on_mount(self):
        self._setup_style()

    def _setup_style(self):
        for s in self.query(Static):
            if "sep" in s.classes:
                s.update("│")

    def set_model(self, model: str):
        self.query_one("#sb-model", Static).update(f"🤖 {model}")

    def set_branch(self, branch: str):
        self.query_one("#sb-branch", Static).update(f"⎇ {branch}")

    def set_errors(self, errors: int, warnings: int):
        parts = []
        if errors:
            parts.append(f"✕ {errors}")
        if warnings:
            parts.append(f"⚠ {warnings}")
        text = " ".join(parts) if parts else "✓ OK"
        self.query_one("#sb-errors", Static).update(text)

    def set_file(self, path: str):
        name = Path(path).name if path else "—"
        self.query_one("#sb-file", Static).update(f"📄 {name}")

    def set_position(self, line: int, col: int):
        self.query_one("#sb-pos", Static).update(f"Ln {line}, Col {col}")

    def set_vim_mode(self, mode: str):
        """Update the vim mode indicator in the status bar."""
        colors = {
            "INSERT": ("🟢", "white"),
            "NORMAL": ("🔵", "blue"),
            "VISUAL": ("🟣", "magenta"),
            "VISUAL LINE": ("🟣", "magenta"),
            "COMMAND": ("🟡", "yellow"),
        }
        icon, _ = colors.get(mode, ("⚪", "white"))
        self.query_one("#sb-vim-mode", Static).update(f"{icon} {mode}")

    def set_encoding(self, enc: str = "UTF-8"):
        self.query_one("#sb-encoding", Static).update(enc)
