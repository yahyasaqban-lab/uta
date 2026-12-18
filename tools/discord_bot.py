"""Uta — Discord Bot adapter.

Connects to Discord via discord.py and relays messages to the Uta daemon.

Usage:
  export DISCORD_BOT_TOKEN=***      uta --discord

Requires: pip install discord.py
"""

import os, sys, asyncio, threading
from pathlib import Path

UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

try:
    import discord
    from discord.ext import commands
except ImportError:
    print("Installing discord.py...")
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "discord.py", "-q", "--break-system-packages"],
                   capture_output=True)
    import discord
    from discord.ext import commands

from ipc import DaemonClient
from core import Agent
from config import Config


class UtaBot(commands.Bot):
    """Discord bot that wraps Uta."""

    def __init__(self, token: str, agent=None, daemon_client=None):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents, help_command=None)
        self.token = token
        self.agent = agent
        self.daemon = daemon_client or DaemonClient()
        self.channels: dict[int, list[dict]] = {}  # channel_id -> history

    async def on_ready(self):
        print(f"🤖 Uta Discord bot ready! (logged in as {self.user})")
        print(f"   Servers: {len(self.guilds)}")
        if self.agent:
            print("   Mode: direct agent")
        elif self.daemon.is_running():
            print("   Mode: daemon-connected")
        else:
            print("   ⚠️ No daemon running — tasks will fail")
        await self.change_presence(activity=discord.Activity(
            type=discord.ActivityType.watching, name="for tasks | uta help"))

    async def on_message(self, msg: discord.Message):
        if msg.author.bot:
            return
        if msg.content.startswith("!"):
            await self.handle_command(msg)
            return
        # Only respond in DMs or when mentioned
        if msg.guild is None or self.user in msg.mentions:
            async with msg.channel.typing():
                result = await self.run_task(msg)
                await msg.reply(result[:1990], mention_author=False)

    async def handle_command(self, msg: discord.Message):
        cmd = msg.content.split()[0].lower()
        args = msg.content[len(cmd):].strip()

        if cmd == "!help":
            e = discord.Embed(title="🤖 Uta Bot", color=0x58a6ff,
                description="AI coding agent. Send me a task in DM or @ me in a channel.")
            e.add_field(name="!status", value="Daemon status", inline=False)
            e.add_field(name="!task <goal>", value="Run a task", inline=False)
            e.add_field(name="!queue", value="Show task queue", inline=False)
            e.add_field(name="!diff", value="Latest git diff", inline=False)
            e.add_field(name="!memory", value="Today's memory notes", inline=False)
            await msg.channel.send(embed=e)

        elif cmd == "!status":
            if self.daemon.is_running():
                s = self.daemon.get_status()
                e = discord.Embed(title="✅ Daemon Running", color=0x3fb950)
                e.add_field(name="Uptime", value=s.get("uptime", "?"))
                e.add_field(name="Tasks", value=str(s.get("task_count", 0)))
                e.add_field(name="Model", value=s.get("model", "?"))
            else:
                e = discord.Embed(title="❌ Daemon Not Running", color=0xf85149,
                    description="Start with: `uta --daemon`")
            await msg.channel.send(embed=e)

        elif cmd == "!queue":
            from task_queue import TaskQueue
            q = TaskQueue()
            stats = q.stats()
            tasks = q.list_tasks(limit=10)
            e = discord.Embed(title="📋 Task Queue", color=0x58a6ff)
            e.add_field(name="Queued", value=str(stats.get("queued", 0)))
            e.add_field(name="Running", value=str(stats.get("running", 0)))
            e.add_field(name="Completed", value=str(stats.get("completed", 0)))
            e.add_field(name="Failed", value=str(stats.get("failed", 0)))
            if tasks:
                e.add_field(name="Recent", value="\n".join(
                    f"[{t.status}] {t.goal[:50]}" for t in tasks[:5]), inline=False)
            await msg.channel.send(embed=e)

        elif cmd == "!task":
            if not args:
                await msg.channel.send("Usage: !task <goal>")
                return
            async with msg.channel.typing():
                result = await self._run(args)
                await msg.reply(result[:1990])

        elif cmd == "!diff":
            if self.daemon.is_running():
                result = self.daemon.send("git diff, say DONE", timeout=30)
                content = result.get("content", "No response")[:1990]
            else:
                content = "Daemon not running"
            await msg.channel.send(f"```diff\n{content}\n```")

        elif cmd == "!memory":
            from datetime import date
            mem = Path.home() / ".uta" / "memory" / f"{date.today().isoformat()}.md"
            if mem.exists():
                await msg.channel.send(f"📝 Today's memory:\n```\n{mem.read_text()[:1500]}\n```")
            else:
                await msg.channel.send("No memory notes for today.")

    async def run_task(self, msg: discord.Message) -> str:
        text = msg.content.replace(f"<@{self.user.id}>", "").strip()
        if not text:
            return "What should I do? Send me a task!"

        self.channels.setdefault(msg.channel.id, [])
        self.channels[msg.channel.id].append({"role": "user", "content": text})

        result = await self._run(text)
        self.channels[msg.channel.id].append({"role": "assistant", "content": result})
        return result

    async def _run(self, task: str) -> str:
        if self.agent:
            # Direct agent mode
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, self.agent.run, task)
            return result or "Done"
        elif self.daemon.is_running():
            result = self.daemon.send(task, timeout=300)
            return result.get("content", "") or "Done"
        else:
            return "❌ Daemon not running. Start with: `uta --daemon`"

    def run_bot(self):
        """Run the bot (blocking)."""
        self.run(self.token)


class DiscordAdapter:
    """Simple wrapper to run Discord bot in a thread."""

    def __init__(self, token: str = "", agent=None):
        self.token = token or os.environ.get("DISCORD_BOT_TOKEN", "") or (Config(Path.cwd()).get_secret("DISCORD_BOT_TOKEN") or "")
        self.agent = agent

    def run_forever(self):
        if not self.token:
            print("❌ DISCORD_BOT_TOKEN not set")
            print("   export DISCORD_BOT_TOKEN=***")
            print("   Or: uta --discord --token YOUR_TOKEN")
            return

        daemon = DaemonClient()
        bot = UtaBot(token=self.token, agent=self.agent, daemon_client=daemon)
        bot.run_bot()
