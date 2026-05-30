"""
Uta v6 — Diagnostics Pane (Redesigned)

Bottom panel diagnostics with severity icons and clickable locations.
"""

from __future__ import annotations

from pathlib import Path

from textual.widgets import Static, ListView, ListItem, Label
from textual.containers import Vertical


class DiagnosticsPane(Vertical):
    """Bottom pane showing LSP diagnostics and messages."""

    SEV_ICONS = {
        "error": ("🔴", "error"),
        "warning": ("🟡", "warning"),
        "info": ("🔵", "info"),
        "hint": ("🟢", "hint"),
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._diagnostics: list[dict] = []

    def compose(self):
        yield Static("🔍 Diagnostics (0)", id="diag-header")
        yield ListView(id="diag-list")

    def add_diagnostic(self, severity: str, message: str, file: str = "", line: int = 0):
        icon, cls = self.SEV_ICONS.get(severity.lower(), ("⚪", "info"))
        loc = f"{Path(file).name}:{line}" if file else ""
        text = f"{icon} [{cls}] {loc} {message}" if loc else f"{icon} {message}"

        self._diagnostics.append({
            "severity": severity, "message": message,
            "file": file, "line": line,
        })

        lv = self.query_one("#diag-list", ListView)
        lv.append(ListItem(Label(text)))
        self._update_header()

    def clear(self):
        self._diagnostics.clear()
        self.query_one("#diag-list", ListView).clear()
        self.query_one("#diag-header", Static).update("🔍 Diagnostics (0)")

    def set_diagnostics(self, diagnostics: list[dict]):
        self.clear()
        for d in diagnostics:
            self.add_diagnostic(
                d.get("severity", "info"),
                d.get("message", ""),
                d.get("file", ""),
                d.get("line", 0),
            )

    def _update_header(self):
        errors = sum(1 for d in self._diagnostics if d["severity"] == "error")
        warnings = sum(1 for d in self._diagnostics if d["severity"] == "warning")
        header = f"🔍 Diagnostics ({len(self._diagnostics)} — {errors} ⚠️ {warnings})"
        self.query_one("#diag-header", Static).update(header)
