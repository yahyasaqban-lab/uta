"""
Uta v6 — Bottom Panel with Tabs

Tabbed bottom panel: Terminal | Problems | Output
"""

from __future__ import annotations

from textual.widgets import Static, TabbedContent, TabPane, RichLog
from textual.containers import Vertical
from textual.message import Message

from tui.terminal_pane import TerminalPane
from tui.diag_pane import DiagnosticsPane


class BottomPanel(Vertical):
    """Tabbed bottom panel — Terminal, Problems, Output."""

    class TabChanged(Message):
        def __init__(self, tab_id: str):
            super().__init__()
            self.tab_id = tab_id

    def __init__(self, cwd: str | None = None, **kwargs):
        super().__init__(**kwargs)
        self._cwd = cwd
        self._terminal: TerminalPane | None = None
        self._diagnostics: DiagnosticsPane | None = None

    def compose(self):
        with TabbedContent(id="bottom-tabs", initial="terminal-tab"):
            with TabPane("▸ Terminal", id="terminal-tab"):
                yield TerminalPane(cwd=self._cwd, id="term-pane")
            with TabPane("⚠ Problems", id="problems-tab"):
                yield DiagnosticsPane(id="diag-pane")
            with TabPane("📋 Output", id="output-tab"):
                yield RichLog(id="output-log", highlight=True, markup=True)

    def on_mount(self):
        self._terminal = self.query_one("#term-pane", TerminalPane)
        self._diagnostics = self.query_one("#diag-pane", DiagnosticsPane)

    @property
    def terminal(self) -> TerminalPane:
        return self._terminal

    @property
    def diagnostics(self) -> DiagnosticsPane:
        return self._diagnostics

    def write_output(self, text: str):
        """Write to the output log tab."""
        output = self.query_one("#output-log", RichLog)
        output.write(text)

    def clear_output(self):
        """Clear the output log."""
        self.query_one("#output-log", RichLog).clear()

    def switch_to(self, tab_id: str):
        """Switch to a specific tab."""
        tabs = self.query_one("#bottom-tabs", TabbedContent)
        tabs.active = tab_id

    def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated):
        self.post_message(self.TabChanged(event.tab.id or ""))
