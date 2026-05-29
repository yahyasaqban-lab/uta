"""Uta v6 — TUI: Diagnostics Pane

LSP diagnostics, errors, and warnings display.
"""

from __future__ import annotations

from textual.widgets import Static, ListView, ListItem, Label
from textual.containers import Vertical
from rich.text import Text as RichText


class DiagnosticsPane(Vertical):
    """Bottom pane showing LSP diagnostics and messages."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._diagnostics: list[dict] = []

    def compose(self):
        yield Static("🔍 Diagnostics (0)", id="diag-header")
        yield ListView(id="diag-list")

    def add_diagnostic(self, severity: str, message: str, file: str = "", line: int = 0):
        """Add a diagnostic entry."""
        sev_map = {
            "error": ("🔴", "error"),
            "warning": ("🟡", "warning"),
            "info": ("🔵", "info"),
            "hint": ("🟢", "hint"),
        }
        icon, cls = sev_map.get(severity.lower(), ("⚪", "info"))
        loc = f"{Path(file).name}:{line}" if file else ""
        text = f"{icon} [{cls}] {loc} {message}" if loc else f"{icon} {message}"

        self._diagnostics.append({
            "severity": severity,
            "message": message,
            "file": file,
            "line": line,
        })

        lv = self.query_one("#diag-list", ListView)
        lv.append(ListItem(Label(text)))

        # Update count
        errors = sum(1 for d in self._diagnostics if d["severity"] == "error")
        warnings = sum(1 for d in self._diagnostics if d["severity"] == "warning")
        header = f"🔍 Diagnostics ({len(self._diagnostics)} — {errors} errors, {warnings} warnings)"
        self.query_one("#diag-header", Static).update(header)

    def clear(self):
        """Clear all diagnostics."""
        self._diagnostics.clear()
        lv = self.query_one("#diag-list", ListView)
        lv.clear()
        self.query_one("#diag-header", Static).update("🔍 Diagnostics (0)")

    def set_diagnostics(self, diagnostics: list[dict]):
        """Replace all diagnostics (from LSP)."""
        self.clear()
        for d in diagnostics:
            self.add_diagnostic(
                d.get("severity", "info"),
                d.get("message", ""),
                d.get("file", ""),
                d.get("line", 0),
            )


from pathlib import Path
