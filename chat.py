"""Uta — Chat adapter layer.

Abstract interface for chat platforms (Telegram, Discord, web, terminal).
Each adapter connects to the Uta daemon via IPC.

Built-in adapters:
- TerminalAdapter: interactive REPL (similar to uta -i but with daemon)
- BaseChatAdapter: foundation for building new adapters
"""

import sys, json, os, threading, time
from pathlib import Path
from typing import Callable

# Add parent to path
UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from ipc import DaemonClient, IPC_DIR


class ChatMessage:
    """A message in a chat conversation."""

    def __init__(self, role: str, content: str, chat_id: str = "default",
                 platform: str = "terminal"):
        self.role = role  # "user" or "assistant" or "system"
        self.content = content
        self.chat_id = chat_id
        self.platform = platform
        self.timestamp = time.time()

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "content": self.content,
            "chat_id": self.chat_id,
            "platform": self.platform,
            "timestamp": self.timestamp,
        }


class BaseChatAdapter:
    """Base class for chat platform adapters.

    Subclasses implement:
    - listen(): start listening for messages
    - send(message): send a response
    - run_forever(): main loop
    """

    def __init__(self, agent_or_daemon=None, name: str = "base"):
        self.name = name
        self._agent = agent_or_daemon
        self._daemon_client = DaemonClient() if not agent_or_daemon else None
        self.history: list[ChatMessage] = []
        self._on_message: Callable | None = None

    def connect_to_daemon(self):
        """Connect to a running daemon."""
        if not self._daemon_client:
            self._daemon_client = DaemonClient()
        if not self._daemon_client.is_running():
            raise ConnectionError("Daemon is not running. Start with: uta --daemon")
        return True

    def send_to_daemon(self, message: str) -> str:
        """Send a message to the daemon and get a response."""
        if not self._daemon_client:
            self.connect_to_daemon()
        result = self._daemon_client.send(message)
        content = result.get("content", "")
        self.history.append(ChatMessage("assistant", content, platform=self.name))
        return content

    def send_direct(self, message: str) -> str:
        """Send directly to an Agent instance (no daemon)."""
        if not self._agent:
            return "No agent configured"
        return self._agent.run(message)

    def add_to_history(self, role: str, content: str, chat_id: str = "default"):
        self.history.append(ChatMessage(role, content, chat_id, self.name))

    def on_message(self, handler: Callable):
        """Register a message handler."""
        self._on_message = handler

    def listen(self):
        """Start listening for messages. Override in subclass."""
        raise NotImplementedError

    def send(self, message: str, chat_id: str = "default"):
        """Send a response. Override in subclass."""
        raise NotImplementedError

    def run_forever(self):
        """Main loop. Override in subclass."""
        raise NotImplementedError


class TerminalAdapter(BaseChatAdapter):
    """Interactive terminal chat connected to the daemon."""

    def __init__(self, agent=None):
        super().__init__(agent_or_daemon=agent, name="terminal")

    def run_forever(self):
        print(f"💬 Uta Chat ({'connected to agent' if self._agent else 'no agent'})")
        print("Ctrl+C or 'exit' to quit.\n")

        while True:
            try:
                msg = input("\n🎯 > ").strip()
                if msg.lower() in ("quit", "exit", "q"):
                    break
                if not msg:
                    continue

                self.add_to_history("user", msg)
                print()

                if self._agent:
                    response = self.send_direct(msg)
                else:
                    response = self.send_to_daemon(msg)

                self.add_to_history("assistant", response)
                print(f"✅ {response[:2000]}")
                if len(response) > 2000:
                    print(f"... (truncated, {len(response)} total chars)")

            except KeyboardInterrupt:
                print("\n👋")
                break


class TelegramAdapter(BaseChatAdapter):
    """
    Telegram bot adapter. Connects to Uta daemon and relays messages.

    Requirements: python-telegram-bot or aiohttp + Telegram API

    Usage:
      export TELEGRAM_BOT_TOKEN=***
      uta --telegram
    """

    def __init__(self, bot_token: str = "", agent=None):
        super().__init__(agent_or_daemon=agent, name="telegram")
        from config import Config
        self.bot_token = bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", "") or (Config(Path.cwd()).get_secret("TELEGRAM_BOT_TOKEN") or "")
        self._running = False

    def run_forever(self):
        if not self.bot_token:
            print("❌ TELEGRAM_BOT_TOKEN not set")
            print("   export TELEGRAM_BOT_TOKEN=***")
            print("   Or pass: uta --telegram --token YOUR_TOKEN")
            return

        if not self._agent:
            try:
                self.connect_to_daemon()
                print("✅ Connected to Uta daemon")
            except ConnectionError as e:
                print(f"⚠️ {e}")
                print("   Starting in direct mode (no daemon)")

        self._running = True
        print("🤖 Uta Telegram bot starting...")
        self._poll_loop()

    def _poll_loop(self):
        """Simple polling-based Telegram bot (no heavy deps)."""
        import urllib.request
        import urllib.parse
        import json

        base = f"https://api.telegram.org/bot{self.bot_token}"
        offset = 0

        print("✅ Telegram bot active! Message @YourBot to chat.")
        print("   (simple polling mode — use python-telegram-bot for webhooks)")

        while self._running:
            try:
                # Get updates
                url = f"{base}/getUpdates?offset={offset}&timeout=30"
                resp = urllib.request.urlopen(url, timeout=35)
                data = json.loads(resp.read())

                for update in data.get("result", []):
                    offset = update["update_id"] + 1
                    msg = update.get("message", {})
                    chat_id = msg.get("chat", {}).get("id")
                    text = msg.get("text", "")

                    if not text or not chat_id:
                        continue
                    if text.startswith("/"):
                        self._handle_command(text, chat_id, base)
                        continue

                    print(f"📨 [{chat_id}] {text[:60]}...")

                    # Process through agent or daemon
                    if self._agent:
                        response = self.send_direct(text)
                    else:
                        response = self.send_to_daemon(text)

                    # Send response
                    self._send_telegram(base, chat_id, response[:4000])
                    self.add_to_history("assistant", response, str(chat_id))
                    print(f"📤 [{chat_id}] ✓")

            except urllib.error.HTTPError as e:
                if e.code == 401:
                    print("❌ Invalid bot token")
                    break
                time.sleep(5)
            except Exception as e:
                time.sleep(5)

    def _handle_command(self, text: str, chat_id: int, base: str):
        """Handle Telegram commands."""
        cmd = text.split()[0].lower()
        if cmd == "/start":
            self._send_telegram(base, chat_id,
                "🤖 *Uta Agent*\n\nI'm your AI coding agent. Send me a task!\n\n"
                "Commands:\n/status — daemon status\n/help — this message")
        elif cmd == "/status":
            if self._daemon_client and self._daemon_client.is_running():
                s = self._daemon_client.get_status()
                msg = (f"✅ Daemon running\n"
                       f"Uptime: {s.get('uptime', '?')}\n"
                       f"Tasks: {s.get('task_count', 0)}\n"
                       f"Model: {s.get('model', '?')}")
            else:
                msg = "❌ Daemon not running"
            self._send_telegram(base, chat_id, msg)
        elif cmd == "/help":
            self._send_telegram(base, chat_id,
                "Send me any task like:\n"
                "• \"fix bug in main.py\"\n"
                "• \"what files changed today?\"\n"
                "• \"run the tests\"\n"
                "• \"/plan refactor auth\"\n"
                "• \"/diff\"")
        else:
            self._send_telegram(base, chat_id, f"Unknown command: {cmd}")

    def _send_telegram(self, base: str, chat_id: int, text: str):
        import urllib.request
        import urllib.parse
        data = urllib.parse.urlencode({
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "Markdown",
        }).encode()
        urllib.request.urlopen(f"{base}/sendMessage", data=data, timeout=10)

    def stop(self):
        self._running = False
