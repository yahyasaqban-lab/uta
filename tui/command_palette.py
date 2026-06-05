"""
Uta v7 — Command Palette

Ctrl+Shift+P palette overlay with fuzzy matching,
keyboard navigation, and command execution.
"""

from __future__ import annotations

from textual.widgets import Static, Input, ListView, ListItem, Label
from textual.containers import Vertical
from textual.message import Message
from textual.reactive import reactive
from textual.binding import Binding
from textual import events
from typing import Optional


class CommandItem:
    """A single command entry in the palette."""

    def __init__(self, icon: str, label: str, shortcut: str,
                 description: str, action: str, params: Optional[dict] = None):
        self.icon = icon
        self.label = label
        self.shortcut = shortcut
        self.description = description
        self.action = action
        self.params = params or {}

    def matches(self, query: str) -> bool:
        """Fuzzy match against label and description."""
        if not query:
            return True
        q = query.lower()
        label_lower = self.label.lower()
        desc_lower = self.description.lower()

        # Direct substring match
        if q in label_lower or q in desc_lower:
            return True

        # Fuzzy character matching
        return self._fuzzy_match(q, label_lower)

    @staticmethod
    def _fuzzy_match(query: str, text: str) -> bool:
        """Check if query chars appear in order in text."""
        qi = 0
        for char in query:
            idx = text.find(char, qi)
            if idx == -1:
                return False
            qi = idx + 1
        return True

    def score(self, query: str) -> int:
        """Rank match quality (higher = better)."""
        if not query:
            return 0
        q = query.lower()
        label = self.label.lower()
        desc = self.description.lower()
        score = 0

        # Exact match bonus
        if q == label:
            score += 100
        elif label.startswith(q):
            score += 80
        elif q in label:
            score += 60
        elif q in desc:
            score += 40
        elif self._fuzzy_match(q, label):
            score += 20

        # Shorter label with match is better
        if score > 0:
            score += max(0, 50 - len(label))
        return score


# Predefined command list
DEFAULT_COMMANDS = [
    CommandItem("📄", "Open File", "Ctrl+O",
                "Open a file from the project", "open_file"),
    CommandItem("💾", "Save", "Ctrl+S",
                "Save current file", "save_file"),
    CommandItem("💾", "Save As", "Ctrl+Shift+S",
                "Save file with new name", "save_as"),
    CommandItem("❌", "Close Tab", "Ctrl+W",
                "Close current editor tab", "close_tab"),
    CommandItem("📂", "Toggle Sidebar", "Ctrl+P",
                "Show/hide the file sidebar", "toggle_sidebar"),
    CommandItem("⬇", "Toggle Bottom Panel", "Ctrl+D",
                "Show/hide the bottom panel", "toggle_bottom"),
    CommandItem("💬", "Focus Chat", "Esc",
                "Move focus to the chat pane", "focus_chat"),
    CommandItem("✏️", "Focus Editor", "Ctrl+E",
                "Move focus to the editor pane", "focus_editor"),
    CommandItem("⌨️", "Run Terminal Command", "Ctrl+`",
                "Execute a command in the terminal", "focus_terminal"),
    CommandItem("❓", "Show Help", "F1",
                "Display keyboard shortcuts and help", "show_help"),
    CommandItem("🚪", "Quit", "Ctrl+Q",
                "Exit Uta", "quit"),
]


class CommandPalette(Static):
    """Ctrl+Shift+P command palette overlay.

    Usage:
        palette = CommandPalette()
        # Show: palette.show_palette()
        # Hide: palette.action_dismiss()
    """

    visible = reactive(False)

    class Selected(Message):
        """Emitted when a command is selected."""
        def __init__(self, command: CommandItem):
            super().__init__()
            self.command = command

    def __init__(self, commands: Optional[list[CommandItem]] = None, **kwargs):
        super().__init__(**kwargs)
        self._all_commands = commands or DEFAULT_COMMANDS
        self._filtered: list[CommandItem] = list(self._all_commands)
        self._selected_index = 0
        self._search_input: Optional[Input] = None
        self._result_list: Optional[ListView] = None
        self._previous_focus = None
        self.styles.display = "none"
        self.styles.z_index = 1000

    def compose(self):
        """Create the command palette UI."""
        with Vertical(classes="command-palette-overlay"):
            yield Input(
                placeholder="Type a command...",
                id="command-search"
            )
            yield ListView(
                *[ListItem(Label(f"{cmd.icon} {cmd.label}")) for cmd in self._filtered],
                id="command-results"
            )

    def on_mount(self):
        """Set up widget references after mount."""
        self._search_input = self.query_one("#command-search", Input)
        self._result_list = self.query_one("#command-results", ListView)
        self.styles.display = "none"

    def show_palette(self):
        """Display the command palette overlay."""
        self._filtered = list(self._all_commands)
        self._selected_index = 0
        self._previous_focus = self.app.focused if hasattr(self.app, 'focused') else None
        self.visible = True
        self.styles.display = "block"
        if self._search_input:
            self._search_input.value = ""
            self._search_input.focus()
        self._update_results()

    def action_dismiss(self):
        """Hide the command palette."""
        self.visible = False
        self.styles.display = "none"
        if self._search_input:
            self._search_input.value = ""
        if self._previous_focus:
            self._previous_focus.focus()

    def on_input_changed(self, event: Input.Changed):
        """Filter commands as user types."""
        if event.input.id == "command-search":
            self._filter_and_select(event.value)

    def _filter_and_select(self, query: str):
        """Filter commands and reset selection."""
        scored = [(cmd, cmd.score(query)) for cmd in self._all_commands
                  if cmd.matches(query)]
        scored.sort(key=lambda x: -x[1])
        self._filtered = [cmd for cmd, _ in scored]
        self._selected_index = 0
        self._update_results()

    def _update_results(self):
        """Rebuild the ListView with filtered results."""
        if not self._result_list:
            return
        self._result_list.clear()

        for cmd in self._filtered[:20]:  # Max 20 visible
            item = ListItem(Label(f"{cmd.icon}  {cmd.label}"))
            self._result_list.append(item)

        if self._filtered:
            self._result_list.index = 0

    def on_list_view_selected(self, event: ListView.Selected):
        """Handle Enter on a selected command."""
        if self._result_list and self._result_list.index is not None:
            idx = self._result_list.index
            if 0 <= idx < len(self._filtered):
                cmd = self._filtered[idx]
                self.action_dismiss()
                self.post_message(self.Selected(cmd))

    def on_key(self, event: events.Key) -> None:
        """Handle keyboard navigation."""
        if not self.visible:
            return

        if event.key == "escape":
            event.prevent_default()
            self.action_dismiss()

        elif event.key == "up":
            event.prevent_default()
            if self._result_list:
                idx = self._result_list.index or 0
                self._result_list.index = max(0, idx - 1)

        elif event.key == "down":
            event.prevent_default()
            if self._result_list:
                idx = self._result_list.index or 0
                self._result_list.index = min(
                    len(self._filtered) - 1,
                    idx + 1
                )

        elif event.key == "enter":
            event.prevent_default()
            if self._result_list and self._result_list.index is not None:
                idx = self._result_list.index
                if 0 <= idx < len(self._filtered):
                    cmd = self._filtered[idx]
                    self.action_dismiss()
                    self.post_message(self.Selected(cmd))

        elif event.key == "tab":
            event.prevent_default()
            self.action_dismiss()

    def handle_command(self, command: CommandItem):
        """Execute a command's action on the app."""
        app = self.app
        action_map = {
            "open_file": lambda: app.action_open_file() if hasattr(app, 'action_open_file') else None,
            "save_file": lambda: app.action_save_file() if hasattr(app, 'action_save_file') else None,
            "save_as": lambda: app.action_save_as() if hasattr(app, 'action_save_as') else None,
            "close_tab": lambda: app.action_close_tab() if hasattr(app, 'action_close_tab') else None,
            "toggle_sidebar": lambda: app.action_toggle_sidebar() if hasattr(app, 'action_toggle_sidebar') else None,
            "toggle_bottom": lambda: app.action_toggle_bottom() if hasattr(app, 'action_toggle_bottom') else None,
            "focus_chat": lambda: app.action_focus_chat() if hasattr(app, 'action_focus_chat') else None,
            "focus_editor": lambda: app.action_focus_editor() if hasattr(app, 'action_focus_editor') else None,
            "focus_terminal": lambda: app.action_focus_terminal() if hasattr(app, 'action_focus_terminal') else None,
            "show_help": lambda: app.action_show_help() if hasattr(app, 'action_show_help') else None,
            "quit": lambda: app.action_quit() if hasattr(app, 'action_quit') else None,
        }

        handler = action_map.get(command.action)
        if handler:
            handler()
        else:
            self.app.notify(f"Unknown command: {command.action}", severity="warning")


# Module-level test
if __name__ == "__main__":
    cmd = CommandItem("📄", "Open File", "Ctrl+O",
                      "Open a file from the project", "open_file")

    assert cmd.matches("open")
    assert cmd.matches("file")
    assert cmd.matches("opn")  # fuzzy: o-p-n in "open"
    assert not cmd.matches("xyz")
    assert cmd.score("open") > cmd.score("file")
    assert cmd.score("open") >= 60  # substring match

    # Test fuzzy matching
    assert CommandItem._fuzzy_match("opn", "open file")
    assert CommandItem._fuzzy_match("fl", "open file")
    assert not CommandItem._fuzzy_match("xyz", "open file")
    assert CommandItem._fuzzy_match("off", "open file")

    # Test command list
    pal = CommandPalette()
    assert len(pal._all_commands) == 11

    scored = [(c, c.score("file")) for c in pal._all_commands if c.matches("file")]
    scored.sort(key=lambda x: -x[1])
    assert len(scored) > 0
    # First result should be Open File
    assert "Open File" in scored[0][0].label

    print("✅ All command_palette.py tests passed!")
