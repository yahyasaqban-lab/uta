"""Uta v6 — TUI: Chat Pane

Agent conversation interface with markdown rendering.
"""

from __future__ import annotations

from textual.widgets import Static, Input
from textual.containers import VerticalScroll, Vertical
from textual.reactive import reactive
from textual.message import Message
from textual import events


class ChatMessage(Static):
    """A single chat message."""

    def __init__(self, sender: str, content: str):
        prefix = "🤖" if sender == "assistant" else "👤"
        super().__init__(f"{prefix} **{sender}**: {content}")
        self.sender = sender


class ChatPane(Vertical):
    """Chat interface for agent conversations."""

    class ChatSubmitted(Message):
        def __init__(self, text: str):
            super().__init__()
            self.text = text

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._messages: list[ChatMessage] = []

    def compose(self):
        with VerticalScroll(id="chat-scroll"):
            yield Static("🤖 **Uta**: Welcome to Uta v6! Ask me anything.")
        yield Input(placeholder="Type a message...", id="chat-input")

    def on_mount(self):
        self.query_one("#chat-input", Input).focus()

    def add_message(self, sender: str, content: str):
        scroll = self.query_one("#chat-scroll", VerticalScroll)
        msg = ChatMessage(sender, content)
        scroll.mount(msg)
        scroll.scroll_end(animate=False)
        self._messages.append(msg)

    def on_input_submitted(self, event: Input.Submitted):
        if event.value.strip():
            self.add_message("user", event.value)
            self.post_message(self.ChatSubmitted(event.value))
            self.query_one("#chat-input", Input).value = ""
