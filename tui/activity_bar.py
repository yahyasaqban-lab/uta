"""
Uta v6 — Activity Bar

Thin icon strip on the left side (Cursor/VSCode style).
Icons: Files, Search, Chat, Extensions, Settings
"""

from __future__ import annotations

from textual.widgets import Static
from textual.containers import Vertical
from textual.message import Message
from textual.reactive import reactive


class ActivityBar(Vertical):
    """Activity bar — thin icon strip with tooltips and active state."""

    class ActivityChanged(Message):
        def __init__(self, section: str):
            super().__init__()
            self.section = section

    active_section: reactive[str] = reactive("files")

    ICONS = {
        "files": ("📁", "Explorer"),
        "search": ("🔍", "Search"),
        "chat": ("💬", "Chat"),
        "source": ("⎇", "Source Control"),
        "extensions": ("🧩", "Extensions"),
        "settings": ("⚙️", "Settings"),
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._buttons: dict[str, Static] = {}

    def compose(self):
        yield Static("", classes="spacer")
        for key, (icon, label) in self.ICONS.items():
            btn = Static(icon, id=f"ab-{key}")
            btn.tooltip = label
            yield btn
        yield Static("", classes="spacer-bottom")

    def on_mount(self):
        for key in self.ICONS:
            self._buttons[key] = self.query_one(f"#ab-{key}", Static)
        self._update_active()

    def _update_active(self):
        for key, btn in self._buttons.items():
            btn.remove_class("active")
            if key == self.active_section:
                btn.add_class("active")

    def on_click(self, event: Static.Clicked) -> None:
        for key, btn in self._buttons.items():
            if event.widget is btn:
                if self.active_section == key:
                    return  # Already active
                self.active_section = key
                self._update_active()
                self.post_message(self.ActivityChanged(key))
                break

    def set_active(self, section: str):
        if section in self.ICONS:
            self.active_section = section
            self._update_active()
