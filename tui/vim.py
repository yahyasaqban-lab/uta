"""
Uta v7 — Vim Mode Engine

Modal editing engine for the Textual-based TUI.
Provides INSERT, NORMAL, VISUAL, and COMMAND modes
with standard vim keybindings.
"""

from __future__ import annotations

from enum import Enum, auto
from typing import Callable, Optional


class VimMode(Enum):
    """Vim mode states."""
    INSERT = auto()
    NORMAL = auto()
    VISUAL = auto()
    VISUAL_LINE = auto()
    COMMAND = auto()


class VimState:
    """Tracks vim mode state, key buffer, and registers.

    Attributes:
        mode: Current vim mode
        key_buffer: Accumulated keys for multi-key commands (dd, yy, etc.)
        command_buffer: Accumulated keys for command mode (:w, :q, etc.)
        last_yank: Yanked text for paste operations
        undo_stack: List of previous text states for undo
        mode_change_callback: Called when mode changes, passes new mode
    """

    MODE_NAMES = {
        VimMode.INSERT: "INSERT",
        VimMode.NORMAL: "NORMAL",
        VimMode.VISUAL: "VISUAL",
        VimMode.VISUAL_LINE: "VISUAL LINE",
        VimMode.COMMAND: "COMMAND",
    }

    def __init__(self, mode_change_callback: Optional[Callable] = None):
        self.mode = VimMode.INSERT
        self.key_buffer = ""
        self.command_buffer = ""
        self.last_yank = ""
        self.undo_stack: list = []
        self.redo_stack: list = []
        self._callback = mode_change_callback
        self._visual_start = 0
        self._visual_end = 0
        self._count_prefix = 0

    @property
    def mode_name(self) -> str:
        """Human-readable mode name."""
        return self.MODE_NAMES.get(self.mode, "INSERT")

    def set_mode(self, mode: VimMode):
        """Change mode and notify callback."""
        self.mode = mode
        self.key_buffer = ""
        self.command_buffer = ""
        self._count_prefix = 0
        if self._callback:
            self._callback(mode)

    def set_callback(self, callback: Callable):
        """Set or update the mode change callback."""
        self._callback = callback

    def push_undo(self, state: str):
        """Save text state for undo."""
        self.undo_stack.append(state)
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def pop_undo(self) -> Optional[str]:
        """Retrieve last undo state."""
        if self.undo_stack:
            state = self.undo_stack.pop()
            self.redo_stack.append(state)
            return state
        return None

    def handle_key(self, key: str, editor_text: str) -> Optional[dict]:
        """Process a keypress based on current mode.

        Args:
            key: The key that was pressed
            editor_text: Current text in the editor

        Returns:
            Optional dict with action and parameters, or None if no action
        """
        if self.mode == VimMode.INSERT:
            return self._handle_insert(key)
        elif self.mode == VimMode.NORMAL:
            return self._handle_normal(key, editor_text)
        elif self.mode == VimMode.VISUAL:
            return self._handle_visual(key, editor_text)
        elif self.mode == VimMode.COMMAND:
            return self._handle_command(key, editor_text)
        return None

    def _handle_insert(self, key: str) -> Optional[dict]:
        """Handle keys in insert mode."""
        if key == "escape":
            self.set_mode(VimMode.NORMAL)
            return {"action": "move_left"}
        return {"action": "insert", "key": key}

    def _handle_normal(self, key: str, text: str) -> Optional[dict]:
        """Handle keys in normal mode with multi-key sequences."""
        # Handle count prefix (digits before a command)
        if key.isdigit() and key != "0":
            self._count_prefix = self._count_prefix * 10 + int(key)
            self.key_buffer += key
            return {"action": "noop"}

        count = max(self._count_prefix, 1)
        self.key_buffer += key

        # Motion keys
        if key == "h":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "move_cursor", "col_offset": -count}
        elif key == "l":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "move_cursor", "col_offset": count}
        elif key == "j":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "move_cursor", "row_offset": count}
        elif key == "k":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "move_cursor", "row_offset": -count}
        elif key == "w":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "move_word_forward", "count": count}
        elif key == "b":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "move_word_back", "count": count}
        elif key == "0":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "move_line_start"}
        elif key == "$":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "move_line_end"}
        elif key == "g":
            if self.key_buffer == "gg":
                self.key_buffer = ""
                self._count_prefix = 0
                return {"action": "move_to_line", "line": 0}
            return {"action": "noop"}
        elif key == "G":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "move_to_line", "line": -1}

        # Edit keys
        elif key == "i":
            self.key_buffer = ""
            self._count_prefix = 0
            self.set_mode(VimMode.INSERT)
            return {"action": "set_mode", "mode": "insert"}
        elif key == "I":
            self.key_buffer = ""
            self._count_prefix = 0
            self.set_mode(VimMode.INSERT)
            return {"action": "move_line_start"}
        elif key == "a":
            self.key_buffer = ""
            self._count_prefix = 0
            self.set_mode(VimMode.INSERT)
            return {"action": "move_right"}
        elif key == "A":
            self.key_buffer = ""
            self._count_prefix = 0
            self.set_mode(VimMode.INSERT)
            return {"action": "move_line_end"}
        elif key == "o":
            self.key_buffer = ""
            self._count_prefix = 0
            self.set_mode(VimMode.INSERT)
            return {"action": "new_line_below"}
        elif key == "O":
            self.key_buffer = ""
            self._count_prefix = 0
            self.set_mode(VimMode.INSERT)
            return {"action": "new_line_above"}
        elif key == "x":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "delete_char", "count": count}
        elif key == "X":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "delete_char_before", "count": count}
        elif key == "d":
            if self.key_buffer == "dd":
                self.key_buffer = ""
                self._count_prefix = 0
                return {"action": "delete_line", "count": count}
            return {"action": "noop"}
        elif key == "y":
            if self.key_buffer == "yy":
                self.key_buffer = ""
                self._count_prefix = 0
                return {"action": "yank_line", "count": count}
            return {"action": "noop"}
        elif key == "p":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "paste_below"}
        elif key == "P":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "paste_above"}
        elif key == "u":
            self.key_buffer = ""
            self._count_prefix = 0
            return {"action": "undo"}
        elif key == "r":
            self.key_buffer = ""
            self._count_prefix = 0
            self.set_mode(VimMode.INSERT)
            return {"action": "replace_char"}

        # Enter command mode
        elif key == ":":
            self.key_buffer = ""
            self._count_prefix = 0
            self.command_buffer = ":"
            self.set_mode(VimMode.COMMAND)
            return {"action": "noop"}

        # Search
        elif key == "/":
            self.key_buffer = ""
            self._count_prefix = 0
            self.command_buffer = "/"
            self.set_mode(VimMode.COMMAND)
            return {"action": "noop"}

        # Enter visual mode
        elif key == "v":
            self.key_buffer = ""
            self._count_prefix = 0
            self._visual_start = 0
            self.set_mode(VimMode.VISUAL)
            return {"action": "set_mode", "mode": "visual"}
        elif key == "V":
            self.key_buffer = ""
            self._count_prefix = 0
            self._visual_start = 0
            self.set_mode(VimMode.VISUAL_LINE)
            return {"action": "set_mode", "mode": "visual_line"}

        self.key_buffer = ""
        self._count_prefix = 0
        return None

    def _handle_visual(self, key: str, text: str) -> Optional[dict]:
        """Handle keys in visual (character) mode."""
        if key == "escape":
            self.set_mode(VimMode.NORMAL)
            return {"action": "clear_selection"}
        elif key == "h":
            return {"action": "select_left"}
        elif key == "l":
            return {"action": "select_right"}
        elif key == "j":
            return {"action": "select_down"}
        elif key == "k":
            return {"action": "select_up"}
        elif key == "w":
            return {"action": "select_word_forward"}
        elif key == "b":
            return {"action": "select_word_back"}
        elif key == "d":
            self.set_mode(VimMode.NORMAL)
            return {"action": "delete_selection"}
        elif key == "y":
            self.set_mode(VimMode.NORMAL)
            return {"action": "yank_selection"}
        elif key == "x":
            self.set_mode(VimMode.NORMAL)
            return {"action": "delete_selection"}
        elif key == "v":
            self.set_mode(VimMode.NORMAL)
            return {"action": "clear_selection"}
        elif key == ":":
            self.command_buffer = ":"
            self.set_mode(VimMode.COMMAND)
            return {"action": "noop"}
        return None

    def _handle_command(self, key: str, text: str) -> Optional[dict]:
        """Handle keys in command mode."""
        if key == "escape":
            self.set_mode(VimMode.NORMAL)
            return {"action": "noop"}
        elif key == "enter":
            cmd = self.command_buffer.strip()
            self.set_mode(VimMode.NORMAL)
            return self._execute_command(cmd, text)
        elif key == "backspace":
            self.command_buffer = self.command_buffer[:-1]
            return {"action": "update_command", "buffer": self.command_buffer}
        elif key == "space":
            self.command_buffer += " "
            return {"action": "update_command", "buffer": self.command_buffer}
        else:
            if len(key) == 1:
                self.command_buffer += key
            return {"action": "update_command", "buffer": self.command_buffer}

    def _execute_command(self, cmd: str, text: str) -> Optional[dict]:
        """Execute a command mode command (:w, :q, etc.)."""
        cmd = cmd.lstrip(":")
        parts = cmd.split()
        base = parts[0] if parts else ""

        if base == "w":
            return {"action": "save_file"}
        elif base == "q":
            return {"action": "quit"}
        elif base == "wq":
            return {"action": "save_and_quit"}
        elif base == "q!":
            return {"action": "force_quit"}
        elif base == "e":
            filename = parts[1] if len(parts) > 1 else ""
            return {"action": "open_file", "filename": filename}
        elif base == "w!":
            return {"action": "force_save"}
        elif base == "help" or base == "h":
            return {"action": "show_help"}
        elif base == "noh":
            return {"action": "clear_search"}
        elif cmd.startswith("/"):
            return {"action": "search", "query": cmd[1:]}
        else:
            return {"action": "unknown_command", "cmd": base}


# Module-level test
if __name__ == "__main__":
    vim = VimState()
    assert vim.mode == VimMode.INSERT
    assert vim.mode_name == "INSERT"

    vim.set_mode(VimMode.NORMAL)
    assert vim.mode == VimMode.NORMAL

    # Test motion keys
    result = vim.handle_key("j", "line1\nline2\nline3")
    assert result == {"action": "move_cursor", "row_offset": 1}

    result = vim.handle_key("k", "line1\nline2\nline3")
    assert result == {"action": "move_cursor", "row_offset": -1}

    result = vim.handle_key("h", "line1\nline2\nline3")
    assert result == {"action": "move_cursor", "col_offset": -1}

    result = vim.handle_key("l", "line1\nline2\nline3")
    assert result == {"action": "move_cursor", "col_offset": 1}

    # Test edit keys
    vim.key_buffer = ""
    result = vim.handle_key("dd", "line1")
    assert result["action"] == "delete_line"

    vim.key_buffer = ""
    result = vim.handle_key("yy", "line1")
    assert result["action"] == "yank_line"

    # Test command mode
    vim.set_mode(VimMode.COMMAND)
    vim.command_buffer = ":w"
    result = vim._execute_command(":w", "")
    assert result == {"action": "save_file"}

    result = vim._execute_command(":q", "")
    assert result == {"action": "quit"}

    result = vim._execute_command(":wq", "")
    assert result == {"action": "save_and_quit"}

    print("✅ All vim.py tests passed!")
