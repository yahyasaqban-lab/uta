"""
Uta v7 — TUI: Main Application

Cursor/VSCode-inspired layout:
  Activity Bar | Sidebar | Content Area
                           | Bottom Panel (Terminal | Problems | Output)
                         Status Bar

Features:
  - Vim mode (INSERT/NORMAL/VISUAL/COMMAND)
  - Ctrl+Shift+P Command Palette
  - Tab-based chat and editor
  - File tree sidebar
  - Bottom panel (terminal, diagnostics)
"""

from __future__ import annotations

import os, sys
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Static, TabbedContent, TabPane
from textual.containers import Horizontal, Vertical

UTA_DIR = Path(__file__).resolve().parent.parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from tui.activity_bar import ActivityBar
from tui.chat_pane import ChatPane
from tui.editor_pane import EditorPane
from tui.file_tree import FileTreePane
from tui.status_bar import UtaStatusBar
from tui.bottom_panel import BottomPanel
from tui.theme import THEME_CSS
from tui.vim import VimState, VimMode
from tui.command_palette import CommandPalette, CommandItem
from config import Config


class UtaTUI(App):
    """Uta Terminal UI — Cursor-inspired coding environment with vim mode."""

    CSS = THEME_CSS

    BINDINGS = [
        Binding("ctrl+p", "toggle_sidebar", "Explorer", key_display="^P"),
        Binding("ctrl+d", "toggle_bottom", "Panel", key_display="^D"),
        Binding("ctrl+`", "focus_terminal", "Terminal", key_display="^`"),
        Binding("ctrl+n", "new_file", "New File", key_display="^N"),
        Binding("ctrl+s", "save_file", "Save", key_display="^S"),
        Binding("ctrl+q", "quit", "Quit", key_display="^Q"),
        Binding("escape", "focus_chat", "Chat", key_display="Esc"),
        Binding("ctrl+e", "focus_editor", "Editor", key_display="^E"),
        Binding("ctrl+shift+p", "command_palette", "Palette", key_display="^⇧P"),
        Binding("ctrl+w", "close_tab", "Close Tab", key_display="^W"),
        Binding("f1", "show_help", "Help", key_display="F1"),
        Binding("tab", "focus_next", "Next", key_display="Tab"),
        Binding("shift+tab", "focus_previous", "Prev", key_display="S-Tab"),
    ]

    def __init__(self, cwd: str | None = None, cfg: Config | None = None):
        super().__init__()
        self.cwd = Path(cwd or os.getcwd()).resolve()
        self.cfg = cfg or Config(self.cwd)
        self._current_file: str | None = None
        self._sidebar_visible = True
        self._bottom_visible = True
        self._vim_mode = VimState(mode_change_callback=self._on_vim_mode_change)

    def compose(self) -> ComposeResult:
        # Activity Bar (leftmost strip)
        yield ActivityBar(id="activity-bar")
        # Sidebar (file tree / search)
        with Vertical(id="sidebar"):
            yield FileTreePane(id="file-tree")
        # Main content area
        with Vertical(id="content-area"):
            with TabbedContent(id="tabs", initial="chat-tab"):
                with TabPane("💬 Chat", id="chat-tab"):
                    yield ChatPane(id="chat-pane")
                with TabPane("📝 Editor", id="editor-tab"):
                    yield EditorPane(id="editor-pane")
            # Bottom panel — Terminal, Problems, Output tabs
            yield BottomPanel(id="bottom-panel", cwd=str(self.cwd))
        # Status bar at bottom
        yield UtaStatusBar(id="status-bar")
        # Command palette overlay
        yield CommandPalette(id="command-palette")

    def on_mount(self) -> None:
        self.title = f"Uta v7 — {self.cwd.name}"
        self.sub_title = "AI Coding Environment"
        
        sb = self.query_one("#status-bar", UtaStatusBar)
        sb.set_model(self.cfg.get("model", "deepseek-chat"))
        sb.set_vim_mode("NORMAL")
        self._update_branch()

    def _update_branch(self):
        try:
            branch = os.popen("git rev-parse --abbrev-ref HEAD 2>/dev/null").read().strip()
            if branch:
                self.query_one("#sb-branch", Static).update(f"⎇ {branch}")
        except Exception:
            pass

    # ── Vim Mode ──

    def _on_vim_mode_change(self, mode: VimMode) -> None:
        """Update status bar when vim mode changes."""
        try:
            sb = self.query_one("#status-bar", UtaStatusBar)
            sb.set_vim_mode(VimState.MODE_NAMES.get(mode, "INSERT"))
        except Exception:
            pass

    def action_toggle_vim_mode(self) -> None:
        """Toggle between INSERT and NORMAL mode."""
        if self._vim_mode.mode == VimMode.INSERT:
            self._vim_mode.set_mode(VimMode.NORMAL)
        else:
            self._vim_mode.set_mode(VimMode.INSERT)

    # ── Command Palette ──

    def action_command_palette(self) -> None:
        """Open the Ctrl+Shift+P command palette."""
        cp = self.query_one("#command-palette", CommandPalette)
        cp.show_palette()

    def on_command_palette_selected(self, event: CommandPalette.Selected) -> None:
        """Handle a command selected from the palette."""
        cmd = event.command
        action_map = {
            "open_file": self.action_open_file,
            "save_file": self.action_save_file,
            "save_as": self.action_save_as,
            "close_tab": self.action_close_tab,
            "toggle_sidebar": self.action_toggle_sidebar,
            "toggle_bottom": self.action_toggle_bottom,
            "focus_chat": self.action_focus_chat,
            "focus_editor": self.action_focus_editor,
            "focus_terminal": self.action_focus_terminal,
            "show_help": self.action_show_help,
            "quit": self.action_quit,
        }
        handler = action_map.get(cmd.action)
        if handler:
            handler()
        else:
            self.notify(f"Unknown: {cmd.action}", severity="warning")

    # ── Actions ──

    def action_toggle_sidebar(self) -> None:
        self._sidebar_visible = not self._sidebar_visible
        self.query_one("#sidebar").display = self._sidebar_visible

    def action_toggle_bottom(self) -> None:
        self._bottom_visible = not self._bottom_visible
        self.query_one("#bottom-panel").display = self._bottom_visible

    def action_focus_terminal(self) -> None:
        self._bottom_visible = True
        bp = self.query_one("#bottom-panel", BottomPanel)
        bp.display = True
        bp.switch_to("terminal-tab")
        bp.terminal.query_one("#term-input").focus()

    def action_new_file(self) -> None:
        editor = self.query_one("#editor-pane", EditorPane)
        editor.new_file()
        self._switch_tab("editor-tab")
        editor.focus()

    def action_save_file(self) -> None:
        self.query_one("#editor-pane", EditorPane).save_file()

    def action_save_as(self) -> None:
        """Save current file with a new name."""
        editor = self.query_one("#editor-pane", EditorPane)
        editor.save_as()

    def action_close_tab(self) -> None:
        """Close the current editor tab."""
        editor = self.query_one("#editor-pane", EditorPane)
        editor.close_file()

    def action_open_file(self) -> None:
        """Open a file (show file tree)."""
        self._sidebar_visible = True
        self.query_one("#sidebar").display = True
        self.query_one("#file-tree", FileTreePane).focus()

    def action_focus_chat(self) -> None:
        self._switch_tab("chat-tab")
        self.query_one("#chat-pane", ChatPane).focus()

    def action_focus_editor(self) -> None:
        self._switch_tab("editor-tab")
        self.query_one("#editor-pane", EditorPane).focus()

    def action_show_help(self) -> None:
        self.push_screen(HelpScreen())

    def _switch_tab(self, tab_id: str):
        self.query_one("#tabs", TabbedContent).active = tab_id

    def _open_file(self, path: str) -> None:
        self._current_file = path
        self._switch_tab("editor-tab")
        editor = self.query_one("#editor-pane", EditorPane)
        editor.load_file(path)
        sb = self.query_one("#status-bar", UtaStatusBar)
        sb.set_file(path)
        sb.set_position(1, 1)

    def _append_chat(self, sender: str, msg: str) -> None:
        self.query_one("#chat-pane", ChatPane).add_message(sender, msg)

    def _add_diagnostic(self, severity: str, msg: str, file: str = "", line: int = 0) -> None:
        bp = self.query_one("#bottom-panel", BottomPanel)
        bp.diagnostics.add_diagnostic(severity, msg, file, line)

    def _on_activity_changed(self, section: str):
        if section == "files":
            self._sidebar_visible = True
            self.query_one("#sidebar").display = True
        elif section == "search":
            self.action_focus_editor()
        elif section == "source":
            self.action_focus_terminal()
            bp = self.query_one("#bottom-panel", BottomPanel)
            bp.terminal.write("⎇ Source Control — use 'git status' in terminal")
        else:
            self.action_focus_chat()

    def on_activity_bar_activity_changed(self, event: ActivityBar.ActivityChanged):
        self._on_activity_changed(event.section)

    def on_file_tree_pane_file_selected(self, event: FileTreePane.FileSelected):
        self._open_file(event.path)


class HelpScreen(Static):
    """Help overlay with keyboard shortcuts."""

    def compose(self) -> ComposeResult:
        yield Static(
            """
            ─── Uta v7  Keyboard Shortcuts ───

            ┌─────────────────┬────────────────────────────┐
            │  Ctrl+P         │  Toggle sidebar             │
            │  Ctrl+D         │  Toggle bottom panel        │
            │  Ctrl+`         │  Focus terminal              │
            │  Ctrl+N         │  New file                   │
            │  Ctrl+S         │  Save file                  │
            │  Ctrl+E         │  Focus editor               │
            │  Escape         │  Focus chat                 │
            │  Ctrl+Shift+P   │  Command palette            │
            │  Ctrl+W         │  Close tab                  │
            │  F1             │  This help                  │
            │  Ctrl+Q         │  Quit                       │
            └─────────────────┴────────────────────────────┘

            Vim Mode: ESC for NORMAL, i for INSERT,
                      : for COMMAND, v for VISUAL

            Press any key to close.
            """
        )

    def on_key(self) -> None:
        self.app.pop_screen()


def run_tui(cwd: str | None = None) -> None:
    """Entry point for uta --tui."""
    app = UtaTUI(cwd=cwd)
    app.run()
