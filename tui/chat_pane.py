"""
Uta v6 — Chat Pane (Redesigned)

Agent conversation interface with markdown rendering and code blocks.
"""

from __future__ import annotations

from textual.widgets import Static, Input, RichLog
from textual.containers import VerticalScroll, Vertical
from textual.message import Message
from rich.text import Text
from rich.panel import Panel
from rich.markdown import Markdown


class ChatMessage(RichLog):
    """A single chat message with markdown rendering."""

    def __init__(self, sender: str, content: str):
        super().__init__(highlight=True, markup=True)
        self.sender = sender
        self.content = content
        self._render()

    def _render(self):
        prefix = "🤖" if self.sender == "assistant" else "👤"
        label = "Uta" if self.sender == "assistant" else "You"
        header = Text(f"{prefix} {label}", style="bold")
        
        if "```" in self.content:
            try:
                md = Markdown(self.content)
                self.write(header)
                self.write(md)
                return
            except Exception:
                pass
        
        self.write(header)
        self.write(Text(self.content))


class ChatPane(Vertical):
    """Chat interface for agent conversations with rich rendering."""

    class ChatSubmitted(Message):
        def __init__(self, text: str):
            super().__init__()
            self.text = text

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def compose(self):
        with VerticalScroll(id="chat-scroll"):
            yield Static(
    "    ██╗   ██╗████████╗ █████╗ \n"
    "    ██║   ██║╚══██╔══╝██╔══██╗\n"
    "    ██║   ██║   ██║   ███████║\n"
    "    ██║   ██║   ██║   ██╔══██║\n"
    "    ╚██████╔╝   ██║   ██║  ██║\n"
    "     ╚═════╝    ╚═╝   ╚═╝  ╚═╝\n"
    "  🐉 Uta v6 — AI Coding Env\n"
    "  ──────────────────────────\n"
    "  Ask me anything about code.\n"
    "  Ctrl+E: Editor  Ctrl+P: Files\n"
    "  Ctrl+D: Panel   Ctrl+`: Terminal"
)
        yield Input(placeholder="Type a message or /command...", id="chat-input")

    def on_mount(self):
        self.query_one("#chat-input", Input).focus()

    def add_message(self, sender: str, content: str):
        scroll = self.query_one("#chat-scroll", VerticalScroll)
        msg = ChatMessage(sender, content)
        scroll.mount(msg)
        scroll.scroll_end(animate=False)

    def on_input_submitted(self, event: Input.Submitted):
        if event.value.strip():
            self.add_message("user", event.value)
            self.post_message(self.ChatSubmitted(event.value))
            self.query_one("#chat-input", Input).value = ""
