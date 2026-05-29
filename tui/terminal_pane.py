"""
Uta v6 — Terminal Pane

Embedded terminal emulator for running commands in the IDE.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from textual.widgets import Static, Input, RichLog
from textual.containers import Vertical
from textual.message import Message
from rich.text import Text
from rich.panel import Panel


class TerminalPane(Vertical):
    """Embedded terminal — run commands, see output."""

    class CommandExecuted(Message):
        def __init__(self, command: str, output: str, exit_code: int):
            super().__init__()
            self.command = command
            self.output = output
            self.exit_code = exit_code

    def __init__(self, cwd: str | None = None, **kwargs):
        super().__init__(**kwargs)
        self._cwd = cwd or "."
        self._history: list[str] = []
        self._history_idx = -1

    def compose(self):
        yield RichLog(id="term-output", highlight=True, markup=True, max_lines=1000)
        yield Input(
            placeholder="$ type a command...",
            id="term-input",
        )

    def on_mount(self):
        self._write_welcome()
        self.query_one("#term-input", Input).focus()

    def _write_welcome(self):
        output = self.query_one("#term-output", RichLog)
        output.write(Panel(
            "Uta Terminal — Ctrl+` to toggle\n"
            "Type commands and see output here.",
            title="🚀 Terminal",
            border_style="dim",
        ))
        output.write("")

    async def on_input_submitted(self, event: Input.Submitted):
        if not event.value.strip():
            return

        cmd = event.value.strip()
        self._history.append(cmd)
        self._history_idx = len(self._history)

        term = self.query_one("#term-output", RichLog)
        prompt = Text(f"$ {cmd}", style="bold green")
        term.write(prompt)

        self.query_one("#term-input", Input).value = ""

        # Execute the command
        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self._cwd,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            exit_code = proc.returncode or 0

            if stdout:
                term.write(Text(stdout.decode().rstrip(), style=""))
            if stderr:
                term.write(Text(stderr.decode().rstrip(), style="red"))
            if exit_code != 0:
                term.write(Text(f"⚠️ Exited with code {exit_code}", style="bold red"))
            else:
                term.write(Text(f"✔ Done in {0:.1f}s", style="dim"))

        except asyncio.TimeoutError:
            term.write(Text("⏱️ Command timed out (30s)", style="bold red"))
        except FileNotFoundError:
            term.write(Text(f"❌ Command not found: {cmd.split()[0]}", style="bold red"))
        except Exception as e:
            term.write(Text(f"❌ Error: {e}", style="bold red"))

        term.write("")
        self.post_message(self.CommandExecuted(cmd, "", 0))

    def write(self, text: str):
        """Write text to the terminal output."""
        self.query_one("#term-output", RichLog).write(text)

    def clear(self):
        """Clear terminal."""
        self.query_one("#term-output", RichLog).clear()
        self._write_welcome()
