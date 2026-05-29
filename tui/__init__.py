"""Uta v6 — TUI: Main Application

Cross-platform terminal UI powered by Textual.
Split-pane layout: FileTree | Content | Diagnostics
"""

from __future__ import annotations

import os, sys
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Header, Footer, Static, TabbedContent, TabPane
from textual.containers import Horizontal, Vertical

UTA_DIR = Path(__file__).resolve().parent.parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from tui.chat_pane import ChatPane
from tui.editor_pane import EditorPane
from tui.diag_pane import DiagnosticsPane
from tui.file_tree import FileTreePane
from tui.status_bar import UtaStatusBar
from config import Config


class UtaTUI(App):
    """Uta Terminal UI — Cursor-inspired coding environment."""

    CSS = """
    Screen {
        background: $surface;
    }

    #main-layout {
        height: 1fr;
    }

    #file-tree {
        width: 28;
        min-width: 16;
        max-width: 40;
        border-right: solid $primary;
        background: $panel;
    }

    #content-area {
        width: 1fr;
        height: 1fr;
    }

    #diag-pane {
        height: 8;
        min-height: 4;
        max-height: 14;
        border-top: solid $primary;
        background: $panel;
    }

    #chat-pane {
        height: 1fr;
    }

    ChatPane {
        height: 1fr;
    }

    EditorPane {
        height: 1fr;
    }

    DiagnosticsPane {
        height: 1fr;
    }

    FileTreePane {
        height: 1fr;
    }

    UtaStatusBar {
        height: 1;
        dock: bottom;
    }
    """

    BINDINGS = [
        Binding("ctrl+p", "toggle_file_tree", "File Tree"),
        Binding("ctrl+d", "toggle_diag_pane", "Diagnostics"),
        Binding("ctrl+n", "new_file", "New File"),
        Binding("ctrl+s", "save_file", "Save"),
        Binding("ctrl+q", "quit", "Quit"),
        Binding("escape", "focus_chat", "Chat"),
        Binding("ctrl+e", "focus_editor", "Editor"),
        Binding("f1", "show_help", "Help"),
        Binding("tab", "focus_next", "Next Pane"),
        Binding("shift+tab", "focus_previous", "Previous Pane"),
    ]

    def __init__(self, cwd: str | None = None, cfg: Config | None = None):
        super().__init__()
        self.cwd = Path(cwd or os.getcwd()).resolve()
        self.cfg = cfg or Config(self.cwd)
        self._current_file: str | None = None
        self._file_tree_visible = True
        self._diag_visible = True
        self._mode = "chat"  # 'chat' or 'edit'

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="main-layout"):
            if self._file_tree_visible:
                yield FileTreePane(id="file-tree")
            with Vertical(id="content-area"):
                with TabbedContent(id="tabs", initial="chat-tab"):
                    with TabPane("💬 Chat", id="chat-tab"):
                        yield ChatPane(id="chat-pane")
                    with TabPane("📝 Editor", id="editor-tab"):
                        yield EditorPane(id="editor-pane")
                if self._diag_visible:
                    yield DiagnosticsPane(id="diag-pane")
        yield UtaStatusBar(id="status-bar")

    def on_mount(self) -> None:
        self.title = f"Uta v6 — {self.cwd.name}"
        self.sub_title = "AI Coding Environment"
        q = self.query_one("#status-bar", UtaStatusBar)
        q.set_mode("chat")
        q.set_model(self.cfg.get("model", "deepseek-chat"))

    # ── Actions ──

    def action_toggle_file_tree(self) -> None:
        self._file_tree_visible = not self._file_tree_visible
        ft = self.query_one("#file-tree")
        ft.display = self._file_tree_visible
        self.query_one("#status-bar", UtaStatusBar).update_status()

    def action_toggle_diag_pane(self) -> None:
        self._diag_visible = not self._diag_visible
        dp = self.query_one("#diag-pane")
        dp.display = self._diag_visible
        self.query_one("#status-bar", UtaStatusBar).update_status()

    def action_new_file(self) -> None:
        editor = self.query_one("#editor-pane", EditorPane)
        editor.new_file()

    def action_save_file(self) -> None:
        editor = self.query_one("#editor-pane", EditorPane)
        editor.save_file()

    def action_focus_chat(self) -> None:
        self.query_one("#chat-pane", ChatPane).focus()

    def action_focus_editor(self) -> None:
        self.query_one("#tabs", TabbedContent).active = "editor-tab"
        self.query_one("#editor-pane", EditorPane).focus()

    def action_show_help(self) -> None:
        self.push_screen(HelpScreen())

    def _open_file(self, path: str) -> None:
        """Open a file in the editor pane."""
        self._current_file = path
        tabs = self.query_one("#tabs", TabbedContent)
        tabs.active = "editor-tab"
        editor = self.query_one("#editor-pane", EditorPane)
        editor.load_file(path)
        sb = self.query_one("#status-bar", UtaStatusBar)
        sb.set_file(path)
        sb.update_status()

    def _append_chat(self, sender: str, msg: str) -> None:
        """Append a message to the chat pane."""
        chat = self.query_one("#chat-pane", ChatPane)
        chat.add_message(sender, msg)

    def _add_diagnostic(self, severity: str, msg: str, file: str = "", line: int = 0) -> None:
        """Add a diagnostic message."""
        diag = self.query_one("#diag-pane", DiagnosticsPane)
        diag.add_diagnostic(severity, msg, file, line)


class HelpScreen(Static):
    """Help overlay screen."""

    def compose(self) -> ComposeResult:
        yield Static(
            """
            ─── Uta v6 Keyboard Shortcuts ───

            Ctrl+P    Toggle file tree
            Ctrl+D    Toggle diagnostics pane
            Ctrl+N    New file
            Ctrl+S    Save file
            Ctrl+E    Focus editor
            Escape    Focus chat
            Tab       Next pane
            F1        This help
            Ctrl+Q    Quit

            ─── Vim Mode (in Editor) ───
            i         Insert mode
            Esc       Normal mode
            v         Visual mode
            :         Command mode
            j/k       Move up/down
            h/l       Move left/right
            w         Next word
            b         Previous word
            dd        Delete line
            yy        Yank line
            p         Paste
            u         Undo
            /         Search

            Press any key to close.
            """
        )

    def on_key(self) -> None:
        self.app.pop_screen()


def run_tui(cwd: str | None = None) -> None:
    """Entry point for uta --tui."""
    app = UtaTUI(cwd=cwd)
    app.run()
