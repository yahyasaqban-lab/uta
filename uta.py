#!/usr/bin/env python3
"""
Uta v7 — AI Coding Agent Platform

Usage:
  uta "task"                            Run a task
  uta --tui                             Terminal UI (Cursor-style IDE)
  uta -i                                Interactive mode
  uta --daemon                          Start background daemon
  uta --send "task"                     Send task to running daemon
  uta --status                          Check daemon status
  uta --stop                            Stop daemon
  uta --chat                            Interactive chat connected to daemon
  uta --telegram                        Start Telegram bot
  uta -C /path                          Set working directory
  uta --model gpt-4o --provider openai  Override model/provider
  uta --gemini-ping                     Test Gemini API connection
  uta --gemini-free <prompt>            Route through Gemini free tier
  uta --diff <file_a> <file_b>          Show side-by-side diff
  uta --magic-doc-scan <dir>            Scan for MAGIC DOC files

Full docs: https://github.com/yahyasaqban-lab/uta
"""

import os, sys, subprocess, re, time, shutil
from pathlib import Path

# Add uta directory to path
UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from config import Config, KNOWN_PROVIDERS


def _interactive_menu(cwd, uta_dir):
    """Show an interactive arrow-key navigable menu with ASCII logo."""
    import sys, os
    try:
        import tty, termios
    except ImportError:
        from win_compat import tty, termios  # Windows: no-op fallback

    # ── ASCII UTA Logo ──
    ESC = '\x1b'
    UTA_LOGO = f"""{ESC}[1;36m
  ██╗   ██╗████████╗ █████╗ 
  ██║   ██║╚══██╔══╝██╔══██╗
  ██║   ██║   ██║   ███████║
  ██║   ██║   ██║   ██╔══██║
  ╚██████╔╝   ██║   ██║  ██║
   ╚═════╝    ╚═╝   ╚═╝  ╚═╝
{ESC}[0m"""
    VERSION_LINE = f"  {ESC}[90mv7 — AI Coding Environment{ESC}[0m"

    items = [
        ("💬  Chat", "Interactive AI chat session"),
        ("🖥️  Terminal UI", "Textual-based TUI IDE"),
        ("🌐  Web GUI", "Web IDE (Cursor-competitive)"),
        ("📡  API Server", "API server on port 8765"),
        ("⚙️  CLI", "Run shell commands"),
        ("🛠  Plugins", "Manage native plugins (Rust/C)"),
        ("🤖  Daemon", "Start/Stop background daemon"),
        ("🚀  Task", "Run a one-shot AI task"),
        ("📋  Queue", "View task queue"),
        ("📞  Telegram", "Start Telegram bot"),
        ("❓  Help", "Show all CLI options"),
    ]

    def getch():
        """Read a single character from stdin (raw mode)."""
        if not sys.stdin.isatty():
            return sys.stdin.read(1) or 'q'
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
            if ch == '\x1b':
                ch2 = sys.stdin.read(1)
                if ch2 == '[':
                    ch3 = sys.stdin.read(1)
                    return f'\x1b[{ch3}'
                return '\x1b' + ch2
            return ch
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)

    selected = 0
    print('\x1b[2J\x1b[H', end='', flush=True)

    try:
        while True:
            print('\x1b[H', end='')
            # Logo
            print(UTA_LOGO)
            print(VERSION_LINE)
            print(f"  {ESC}[90mWorking in: {cwd}{ESC}[0m\n")
            # Menu items
            for i, (label, desc) in enumerate(items):
                cursor = "\x1b[1;36m▶\x1b[0m" if i == selected else " "
                sel = "\x1b[7;97m" if i == selected else "\x1b[97m"
                reset = "\x1b[27m" if i == selected else "\x1b[0m"
                print(f"  {cursor} {sel}{label:<18}{reset}  \x1b[90m{desc}\x1b[0m")
            print(f"\n  \x1b[90m↑↓ navigate  ↵ select  q quit\x1b[0m")
            print(f"\x1b[{len(items) + 11}A", end='')

            ch = getch()
            if ch == '\x1b[A' and selected > 0:
                selected -= 1
            elif ch == '\x1b[B' and selected < len(items) - 1:
                selected += 1
            elif ch in ('\r', '\n'):
                break
            elif ch.lower() == 'q':
                print('\x1b[2J\x1b[H', end='', flush=True)
                print("  👋 Bye!")
                return

    except KeyboardInterrupt:
        print('\x1b[2J\x1b[H', end='', flush=True)
        print("  👋 Bye!")
        return

    print('\x1b[2J\x1b[H', end='', flush=True)

    # ── Execute Selection ──
    label, _ = items[selected]

    if selected == 0:  # Chat — show UTA header like Claude CLI
        ESC = '\x1b'
        print(f"""{ESC}[2J{ESC}[H""", end='')
        print(f"""{ESC}[1;36m
  ██╗   ██╗████████╗ █████╗ 
  ██║   ██║╚══██╔══╝██╔══██╗
  ██║   ██║   ██║   ███████║
  ██║   ██║   ██║   ██╔══██║
  ╚██████╔╝   ██║   ██║  ██║
   ╚═════╝    ╚═╝   ╚═╝  ╚═╝
{ESC}[0m""")
        # Model info + separator
        from core import Agent
        from config import Config
        cfg = Config(cwd)
        ag = Agent(cwd=cwd, mode="allow", cfg=cfg)
        print(f"  {ESC}[90m{ag.model}{ESC}[0m  —  {ESC}[90m{cfg.get('provider', '?')}{ESC}[0m")
        print(f"  {ESC}[90m{'─' * 60}{ESC}[0m")
        while True:
            try:
                t = input(f"\n  {ESC}[1;36m🎯{ESC}[0m > ").strip()
                if t.lower() in ("quit", "exit", "q"):
                    break
                if t.lower() in ("help", "/help"):
                    print(f"  Commands: /help, /clear, /model, /cost")
                    continue
                if t:
                    result = ag.run(t)
                    print(f"\n  {ESC}[1;32m✅{ESC}[0m {result}")
            except KeyboardInterrupt:
                print(f"\n  👋 Bye!")
                break

    elif selected == 1:  # TUI
        from tui import run_tui
        run_tui(str(cwd))

    elif selected == 2:  # Web GUI
        _run_web_api(type('a', (), {'web': True, 'api': False})(), uta_dir, sys.executable)

    elif selected == 3:  # API Server
        _run_web_api(type('a', (), {'web': False, 'api': True})(), uta_dir, sys.executable)

    elif selected == 4:  # CLI — persistent mini-shell
        import subprocess
        print(f"  {ESC}[90mCLI mode — type commands, or 'exit' to go back{ESC}[0m")
        while True:
            try:
                t = input(f"  {ESC}[1;33m${ESC}[0m ").strip()
                if t.lower() in ("exit", "quit", "q"):
                    break
                if not t:
                    continue
                r = subprocess.run(t, shell=True, cwd=cwd,
                                   capture_output=False, text=True, timeout=120)
            except KeyboardInterrupt:
                print()
                break
            except subprocess.TimeoutExpired:
                print("  Command timed out (120s)")

    elif selected == 5:  # Plugins
        import subprocess as _sp
        plugin_bin = _sp.run(["which", "uta-plugin"], capture_output=True, text=True).stdout.strip()
        if not plugin_bin:
            print(f"  {ESC}[33m⚠ uta-plugin not found!{ESC}[0m")
            print(f"  Build it: cd plugins && make && make install")
        else:
            r = _sp.run([plugin_bin, "list"], capture_output=True, text=True)
            print(f"  {ESC}[1;36m🔌 Native Plugins{ESC}[0m")
            print(f"  {ESC}[90m{'─' * 50}{ESC}[0m")
            if r.stdout.strip():
                print(f"  {r.stdout.strip()}")
            else:
                print(f"  No plugins loaded.")
                print(f"  Drop .so/.dylib/.dll files in ~/.local/share/uta/plugins/\n")
            # Show all tools
            r2 = _sp.run([plugin_bin, "tools"], capture_output=True, text=True)
            if r2.stdout.strip():
                print(f"  {ESC}[90mAvailable tools:{ESC}[0m")
                for line in r2.stdout.strip().split('\n'):
                    print(f"    {line}")

    elif selected == 6:  # Daemon
        print("""  🤖 Daemon Options:
    1) Start daemon (background)
    2) Stop daemon
    3) Daemon status
  """)
        dch = input("  Select (1-3): ").strip()
        if dch == "1":
            from daemon import start_daemon
            import threading
            dt = threading.Thread(target=start_daemon, args=(cwd,), daemon=True)
            dt.start()
            print("  ✅ Daemon started in background")
        elif dch == "2":
            from daemon import stop_daemon
            print(f"  {stop_daemon()}")
        elif dch == "3":
            from daemon import daemon_status
            print(f"  {daemon_status()}")

    elif selected == 7:  # Task
        t = input("  Task: ").strip()
        if t:
            from core import Agent
            from config import Config
            cfg = Config(cwd)
            ag = Agent(cwd=cwd, cfg=cfg)
            print(f"\n  ✅ {ag.run(t)}")

    elif selected == 8:  # Queue
        from task_queue import TaskQueue
        q = TaskQueue()
        stats = q.stats()
        tasks = q.list_tasks()
        print(f"  📋 Task Queue ({sum(stats.values())} total)")
        print(f"     Queued: {stats.get('queued', 0)} | Running: {stats.get('running', 0)} | "
              f"Completed: {stats.get('completed', 0)} | Failed: {stats.get('failed', 0)}")
        if tasks:
            print()
            for t in tasks[:10]:
                print(f"     [{t.status}] #{t.id}: {t.goal[:60]}")

    elif selected == 9:  # Telegram
        from chat import TelegramAdapter
        adapter = TelegramAdapter()
        adapter.run_forever()

    elif selected == 10:  # Help
        print("""
  🐉 Uta — Full CLI Usage

  uta <task>               Run a task
  uta --web                Start Web GUI + API server
  uta --api                Start API server only
  uta --tui                Terminal UI (Cursor-style IDE)
  uta -i                   Interactive mode
  uta --daemon             Start background daemon
  uta --chat               Interactive chat with daemon
  uta --telegram           Start Telegram bot
  uta --model <model>      Override AI model
  uta --provider <prov>    Override AI provider
  uta -C /path             Set working directory
  uta --diff <a> <b>       Side-by-side file diff
  uta --queue              View task queue

  Full docs: https://github.com/yahyasaqban-lab/uta
        """)


def _run_web_api(a, uta_dir, python):
    """Start API server and optionally the web GUI."""
    import subprocess, time

    env = os.environ.copy()
    host = getattr(a, "host", None) or env.get("UTA_HOST") or "127.0.0.1"
    env["UTA_HOST"] = host
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host

    api_proc = subprocess.Popen(
        [python, str(uta_dir / "server" / "launch.py")],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=env,
    )
    time.sleep(2)

    if a.web:
        web_proc = subprocess.Popen(
            ["npm", "run", "dev"],
            cwd=str(uta_dir / "web"),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env,
        )
        print(f"""
  🐉 Uta v7 — Cursor-Competitive Web IDE

  🌐 Web GUI : http://localhost:3000
  📡 API     : http://{shown_host}:8765  (token saved in ~/.uta/api.token)

  Press Ctrl+C to stop both
        """)
        try:
            web_proc.wait()
        except KeyboardInterrupt:
            web_proc.kill()
            api_proc.kill()
    else:
        print(f"""
  🐉 Uta v7 API Server

  📡 http://{shown_host}:8765  (token saved in ~/.uta/api.token)
  📖 Endpoints: /api/health, /api/chat, /api/git/*, /api/ai/*, /api/files/*, /api/diff

  Press Ctrl+C to stop
        """)
        try:
            api_proc.wait()
        except KeyboardInterrupt:
            api_proc.kill()


def _classify_tool_result(res_txt: str) -> tuple[str, str]:
    """Classify a tool output string into (status, short_reason).

    status is one of: 'ok', 'skipped', 'error'.
    """
    txt = (res_txt or "").strip()
    if txt.startswith("[LOOP GUARD]"):
        if "budget" in txt.lower():
            return "skipped", "budget limit"
        return "skipped", "duplicate"
    if txt.startswith("NOT FOUND:"):
        return "error", "not found"
    if txt.startswith("IS DIR:"):
        return "error", "is directory"
    if txt.startswith(("[BLOCKED", "[SECURITY BLOCKED", "🛡️ BLOCKED")):
        return "error", "blocked"
    if txt.startswith("Command timed out"):
        return "error", "timed out"
    if txt.startswith(("fetch error:", "search error:", "Browser error:", "Error", "Tool error")):
        import re as _re
        m = _re.search(r"HTTP\s+(\d{3})", txt)
        if m:
            return "error", f"HTTP {m.group(1)}"
        return "error", "failed"
    return "ok", ""


def main():
    import argparse
    import arabic_terminal

    arabic_terminal.ensure_utf8_stdio()

    # Short subcommand aliases: `uta web`, `uta api`, `uta a2a`, `uta tui`, `uta mcp`, `uta setup`, `uta models`, `uta menu`, `uta integrate`, `uta doctor`, `uta config`, `uta arabic`
    _SHORT_CMDS = {"web", "api", "a2a", "tui", "mcp", "setup", "models", "menu", "integrate", "doctor", "config", "arabic", "status", "stop", "daemon", "chat"}
    if len(sys.argv) >= 2 and sys.argv[1] in _SHORT_CMDS:
        sys.argv[1] = f"--{sys.argv[1]}"

    p = argparse.ArgumentParser(
        description="Uta v7 — AI Coding Agent Platform",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Core
    p.add_argument("task", nargs="*", help="Task or command")
    p.add_argument("--cwd", "-C", help="Working directory")
    p.add_argument("--mode", "-m", choices=["ask", "allow", "deny"], help="Permission mode")
    p.add_argument("--interactive", "-i", action="store_true", help="Interactive mode")
    p.add_argument("--quiet", "-q", action="store_true", help="Minimal output")
    p.add_argument("--version", "-V", action="store_true", help="Show version")
    p.add_argument("--model", help="Override model")
    p.add_argument("--provider", help="Override provider (ollama, lmstudio, anthropic, gemini, openai, deepseek, mistral, groq, etc.)")
    p.add_argument("--api-key", help="API key for cloud/custom provider")
    p.add_argument("--base-url", help="Custom OpenAI-compatible base URL")
    p.add_argument("--models", action="store_true", help="List available local & cloud models")
    p.add_argument("--setup", action="store_true", help="Interactive arrow-key onboarding wizard (provider, model, keys, gateways)")
    p.add_argument("--doctor", action="store_true", help="Run health & readiness check (local LLMs, keys, gateways, MCP, Hayula)")
    p.add_argument("--config", action="store_true", help="Show or manage config (path | get <key> | set <key> <val> | edit | soul)")
    p.add_argument("--arabic", action="store_true", help="Configure/test Termux Arabic shaping & BiDi (on | off | auto | align | font | test)")

    # Daemon commands
    p.add_argument("--daemon", "-d", action="store_true", help="Start background daemon")
    p.add_argument("--send", "-s", help="Send a task to the running daemon", metavar="TASK")
    p.add_argument("--status", action="store_true", help="Check daemon status")
    p.add_argument("--stop", action="store_true", help="Stop the daemon")

    # Chat
    p.add_argument("--chat", action="store_true", help="Interactive chat (connects to daemon)")
    p.add_argument("--telegram", action="store_true", help="Start Telegram bot")
    p.add_argument("--serve", action="store_true", help="Start web dashboard")
    p.add_argument("--port", type=int, default=9090, help="Dashboard port (default: 9090)")
    p.add_argument("--discord", action="store_true", help="Start Discord bot")
    p.add_argument("--review-pr", help="Review a GitHub PR: https://github.com/owner/repo/pull/N")
    p.add_argument("--review-watch", nargs="*", metavar="owner/repo", help="Watch repos for new PRs (auto-review)")

    # Queue
    p.add_argument("--queue", action="store_true", help="Show task queue")
    p.add_argument("--queue-add", help="Add a task to the queue", metavar="TASK")
    p.add_argument("--queue-clear", action="store_true", help="Clear completed tasks")

    # Watchers
    p.add_argument("--watcher-add", nargs=3,
                   metavar=("NAME", "PATH", "ACTION"),
                   help="Add file watcher: name path action")
    p.add_argument("--watcher-list", action="store_true", help="List file watchers")
    p.add_argument("--watcher-remove", help="Remove file watcher", metavar="NAME")

    # Orchestrator
    p.add_argument("--orchestrate", help="Run multi-agent orchestration (JSON spec file)",
                   metavar="SPEC_FILE")

    # V6 new features
    p.add_argument("--tui", action="store_true", help="Terminal UI (Cursor-style IDE)")
    p.add_argument("--gemini-ping", action="store_true", help="Test Gemini API connection")
    p.add_argument("--gemini-free", help="Route through Gemini free tier", metavar="PROMPT")
    p.add_argument("--diff", nargs=2, metavar=("FILE_A", "FILE_B"), help="Show side-by-side diff")
    p.add_argument("--magic-doc-scan", help="Scan directory for MAGIC DOC files", metavar="DIR")

    # Web GUI / API / MCP / A2A
    p.add_argument("--web", action="store_true", help="Start API server + Web GUI (http://localhost:3000)")
    p.add_argument("--api", action="store_true", help="Start API server only (http://127.0.0.1:8765)")
    p.add_argument("--a2a", action="store_true", help="Start A2A agent-to-agent HTTP server (http://127.0.0.1:8650)")
    p.add_argument("--host", default=None, help="Bind host for --web/--api/--serve/--a2a (default: 127.0.0.1)")
    p.add_argument("--mcp", action="store_true", help="Run as stdio MCP server for external AI agents")
    p.add_argument("--menu", action="store_true", help="Open classic arrow-key launcher menu")
    p.add_argument("--integrate", action="store_true", help="Register Uta MCP tools into ~/hayula-agents/config.yaml")
    p.add_argument("--research", metavar="TOPIC", help="Run multi-step deep research (plan -> parallel search/fetch -> Siyaq compression -> cited report)")
    p.add_argument("--no-siyaq", action="store_true", help="Disable hayula-siyaq token compression for this run")

    a = p.parse_args()

    if a.version:
        print("Uta v7 — AI Coding Agent Platform"); return

    cwd = Path(a.cwd).resolve() if a.cwd else Path.cwd()
    mode = a.mode or os.environ.get("UTA_MODE", "ask")
    if a.quiet or a.interactive:
        mode = "allow"

    if a.research:
        from core import Agent
        cfg = Config(cwd)
        if a.model:
            cfg.set("model", a.model)
        if a.provider:
            cfg.set("provider", a.provider)
        if a.base_url:
            cfg.set("base_url", a.base_url)
        if a.no_siyaq:
            cfg.set("siyaq_compress", False)
        ag = Agent(cwd=cwd, mode="allow", cfg=cfg)
        try:
            ag.tools.on_output = lambda _n, ln: print(f"  🔎 {ln}", flush=True)
            print(ag.tools.deep_research(topic=a.research, depth="standard", save_report=True))
        finally:
            ag.close()
        return

    if a.mcp:
        from mcp_server import serve_mcp
        serve_mcp(cwd, mode=mode)
        return

    if a.a2a:
        import uvicorn
        import a2a_server
        a2a_host = a.host or os.environ.get("UTA_HOST", "127.0.0.1")
        a2a_port = int(os.environ.get("UTA_A2A_PORT", "8650"))
        print(f"🤝 Uta A2A Server → http://{a2a_host}:{a2a_port} (/agent.json, /a2a/tasks)")
        uvicorn.run(a2a_server.app, host=a2a_host, port=a2a_port)
        return

    def _integrate_hayula() -> None:
        import yaml
        hayula_home = Path(os.environ.get("HAYULA_HOME", str(Path.home() / "hayula-agents")))
        hayula_home.mkdir(parents=True, exist_ok=True)
        cfg_file = hayula_home / "config.yaml"
        data = {}
        if cfg_file.exists():
            data = yaml.safe_load(cfg_file.read_text(encoding="utf-8")) or {}
        data.setdefault("mcp", {}).setdefault("servers", {})["uta"] = {
            "command": sys.executable,
            "args": [str(UTA_DIR / "mcp_server.py"), "--cwd", str(cwd), "--mode", "allow"],
        }
        cfg_file.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        print(f"✅ Registered Uta MCP server (27 tools) in {cfg_file}")
        print("   Now `hayula` can use Uta's tools, and `hayula --provider uta` routes through Uta (:8765/v1)!")

    if a.integrate:
        _integrate_hayula()
        return

    # ── Daemon Commands ──

    if a.daemon:
        from daemon import start_daemon

        # Combo: daemon + telegram
        if a.telegram:
            import threading
            print("🚀 Starting Uta daemon + Telegram bot...")
            dt = threading.Thread(target=start_daemon, args=(cwd,), daemon=True)
            dt.start()
            time.sleep(2)
            from chat import TelegramAdapter
            adapter = TelegramAdapter()
            adapter.run_forever()
            return

        # Combo: daemon + chat
        if a.chat:
            import threading
            print("🚀 Starting Uta daemon + chat...")
            dt = threading.Thread(target=start_daemon, args=(cwd,), daemon=True)
            dt.start()
            time.sleep(1)
            from chat import TerminalAdapter
            adapter = TerminalAdapter()
            print("💬 Connected to daemon")
            adapter.run_forever()
            return

        start_daemon(cwd=cwd)
        return

    if a.stop:
        from daemon import stop_daemon
        print(stop_daemon())
        return

    if a.status:
        from daemon import daemon_status
        print(daemon_status())
        return

    if a.send:
        from daemon import send_task
        result = send_task(a.send, timeout=600)
        print(result)
        # Save result to file for long outputs
        return

    # ── V6: TUI (Cursor-style IDE) ──

    if a.tui:
        from tui import run_tui
        print("🐉 Uta v7 — Terminal UI")
        run_tui(cwd=str(cwd))
        return

    # ── V6: Gemini Commands ──

    if a.gemini_ping:
        from services.gemini import check_gemini_key
        ok = check_gemini_key()
        print("✅ Gemini API: connected" if ok else "❌ Gemini API: not configured")
        return

    if a.gemini_free:
        from services.gemini import FreeTierRouter, GeminiClient
        gem = GeminiClient()
        router = FreeTierRouter(gem)
        result, route = router.route(a.gemini_free)
        print(f"[{route}] {result}")
        return

    # ── V6: Diff ──

    if a.diff:
        file_a, file_b = a.diff
        from tools.diff_view import file_diff
        print(file_diff(file_a, file_b))
        return

    # ── V6: Magic Doc Scan ──

    if a.magic_doc_scan:
        from magic_docs import MagicDocs
        from forked_agent import ForkedAgentManager
        from memory import Memory
        from core import Agent
        cfg = Config(cwd)
        mem = Memory(cfg)
        fm = ForkedAgentManager(Agent, cfg, cwd)
        md = MagicDocs(fm.get("magic-docs"), mem)
        found = md.scan_for_magic_docs(a.magic_doc_scan)
        if found:
            print(f"📖 Found {len(found)} MAGIC DOC files:")
            for e in found:
                print(f"  📄 {e['title']} @ {e['path']}")
        else:
            print("No MAGIC DOC files found.")
        return

    if a.serve:
        port = a.port or 9090
        sys.path.insert(0, str(UTA_DIR / "ui"))
        from ui.server import run
        print(f"🌐 Starting Uta Dashboard...")
        # Start daemon automatically if not running
        from ipc import DaemonClient
        if not DaemonClient().is_running():
            print("   Daemon not running, starting automatically...")
            import threading
            from daemon import start_daemon
            dt = threading.Thread(target=start_daemon, args=(cwd,), daemon=True)
            dt.start()
            time.sleep(3)
        run(host=a.host or os.environ.get("UTA_HOST", "127.0.0.1"), port=port)
        return

    if a.chat:
        from ipc import DaemonClient
        client = DaemonClient()
        if client.is_running():
            from chat import TerminalAdapter
            adapter = TerminalAdapter()
            print("💬 Connected to Uta daemon")
            adapter.run_forever()
        else:
            # Fallback: direct agent
            cfg = Config(cwd)
            if a.model:
                cfg.set("model", a.model)
            if a.provider:
                cfg.set("provider", a.provider)
            from core import Agent
            agent = Agent(cwd=cwd, mode="allow", cfg=cfg)
            from chat import TerminalAdapter
            adapter = TerminalAdapter(agent=agent)
            adapter.run_forever()
        return

    if a.telegram:
        from chat import TelegramAdapter
        adapter = TelegramAdapter()
        adapter.run_forever()
        return

    if a.discord:
        from tools.discord_bot import DiscordAdapter
        adapter = DiscordAdapter()
        adapter.run_forever()
        return

    if a.review_pr:
        from tools.code_review import CodeReviewer
        cfg = Config(cwd)
        reviewer = CodeReviewer(cwd=cwd, cfg=cfg)
        result = reviewer.review_pr(a.review_pr)
        if "error" in result:
            print(f"❌ {result['error']}")
        else:
            print(f"\n🔍 Review for: {result.get('pr_title', 'PR')}")
            print(f"   Score: {result.get('score', '?')}/10")
            print(f"\n{result.get('review', '')[:2000]}")
        return

    if a.review_watch is not None:
        repos = a.review_watch or []
        if not repos:
            # Try to detect from git remote
            r = subprocess.run(["git", "remote", "get-url", "origin"],
                              capture_output=True, text=True, timeout=5, cwd=cwd)
            url = r.stdout.strip()
            m = re.search(r'github\.com[:/]([^/]+/[^/.]+)', url)
            if m:
                repos = [m.group(1)]
                print(f"   Detected repo: {repos[0]}")
        if not repos:
            print("❌ No repos specified. Usage: uta --review-watch owner/repo")
            return
        from tools.code_review import CodeReviewer
        cfg = Config(cwd)
        reviewer = CodeReviewer(cwd=cwd, cfg=cfg)
        reviewer.watch_prs(repos)
        return

    # ── Queue Commands ──

    if a.queue:
        from task_queue import TaskQueue
        q = TaskQueue()
        stats = q.stats()
        tasks = q.list_tasks()
        print(f"📋 Task Queue ({sum(stats.values())} total)")
        print(f"   Queued: {stats.get('queued', 0)} | Running: {stats.get('running', 0)} | "
              f"Completed: {stats.get('completed', 0)} | Failed: {stats.get('failed', 0)}")
        if tasks:
            print()
            for t in tasks[:10]:
                print(f"  [{t.status}] #{t.id}: {t.goal[:60]}")
        return

    if a.queue_add:
        from task_queue import TaskQueue
        q = TaskQueue()
        tid = q.add(a.queue_add, priority="normal")
        print(f"✅ Task added with ID: {tid}")
        return

    if a.queue_clear:
        from task_queue import TaskQueue
        q = TaskQueue()
        count = q.clear_completed()
        print(f"Cleared {count} completed/failed tasks")
        return

    # ── Watcher Commands ──

    if a.watcher_add:
        name, path, action = a.watcher_add
        from watcher import WatcherManager
        wm = WatcherManager()
        result = wm.add(name=name, path=path, action=action)
        print(result)
        return

    if a.watcher_list:
        from watcher import WatcherManager
        wm = WatcherManager()
        watchers = wm.list_watchers()
        if not watchers:
            print("No file watchers configured.")
        else:
            print("👀 File Watchers:")
            for w in watchers:
                print(f"  {w['name']}: {w['watch_type']} {w['path']}/{w['pattern']}")
                print(f"    Action: {w['action'][:60]}")
        return

    if a.watcher_remove:
        from watcher import WatcherManager
        wm = WatcherManager()
        print(wm.remove(a.watcher_remove))
        return

    # ── Orchestrator ──

    if a.orchestrate:
        import json
        from orchestrator import Orchestra
        cfg = Config(cwd)
        spec_path = Path(a.orchestrate)
        spec = json.loads(spec_path.read_text())

        orch = Orchestra(cwd, cfg)
        mode = spec.get("mode", "supervisor")
        tasks = spec.get("tasks", [])

        print(f"🎻 Orchestrator mode: {mode} ({len(tasks)} tasks)")
        if mode == "supervisor":
            result = orch.supervisor(spec.get("plan", ""), tasks)
        elif mode == "pipeline":
            result = orch.pipeline(tasks)
        elif mode == "fan_out":
            result = orch.fan_out(tasks, max_workers=spec.get("workers", 3))
        else:
            print(f"Unknown mode: {mode}")
            return

        print(json.dumps(result, indent=2)[:5000])
        return

    # ── Web GUI / API Server ──

    if a.web or a.api:
        _run_web_api(a, UTA_DIR, sys.executable)
        return

    # ── Default: Run a task, interactive, or show menu ──

    cfg = Config(cwd)
    if a.model:
        cfg.set("model", a.model)
    if a.provider:
        cfg.set("provider", a.provider)
    if a.base_url:
        cfg.set("base_url", a.base_url)
    if a.api_key:
        cfg.set("api_key", a.api_key)
    if a.no_siyaq:
        cfg.set("siyaq_compress", False)

    if a.models:
        models = cfg.list_available_models()
        print("📋 Available Models:")
        if not models:
            print("  (none detected — start Ollama/LM Studio or run `uta --setup`)")
        for m in models:
            tag = "local" if m.get("local") else "cloud"
            print(f"  • {m['provider']}/{m['id']} [{tag}]")
        return

    def _arrow_select(title: str, options: list[tuple[str, str]], default_idx: int = 0) -> str | None:
        """Arrow-key selector for TTY terminals, with clean numbered fallback when piped."""
        if not sys.stdin.isatty():
            print(f"\n  \x1b[1;36m{title}\x1b[0m")
            for idx, (val, label) in enumerate(options, 1):
                mark = " (default)" if idx - 1 == default_idx else ""
                print(f"    {idx:2d}) {label}{mark}")
            try:
                raw = input(f"  Choose [1-{len(options)}, default {default_idx + 1}]: ").strip()
            except EOFError:
                raw = ""
            if not raw:
                return options[default_idx][0]
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return options[int(raw) - 1][0]
            for val, _ in options:
                if raw.lower() == val.lower():
                    return val
            return None

        try:
            import tty, termios
        except ImportError:
            from win_compat import tty, termios
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        sel = max(0, min(default_idx, len(options) - 1))
        print(f"\n  \x1b[1;36m{title}\x1b[0m \x1b[90m(↑↓ move · Enter select · Esc cancel)\x1b[0m")

        import shutil as _sh
        term_rows, term_cols = _sh.get_terminal_size((80, 24)).lines, _sh.get_terminal_size((80, 24)).columns
        visible = max(3, min(len(options), term_rows - 14))  # leave room for the pinned header/footer
        top = 0
        shown_lines = 0

        def _clip(text: str, width: int) -> str:
            plain = re.sub(r"\x1b\[[0-9;]*m", "", text)
            return text if len(plain) <= width else plain[: max(width - 1, 1)] + "…"

        def draw(first: bool = False):
            nonlocal top, shown_lines
            if not first and shown_lines:
                sys.stdout.write(f"\x1b[{shown_lines}A")
            top = min(max(top, sel - visible + 1), sel)
            lines = []
            if len(options) > visible:
                lines.append(f"\x1b[90m    {'↑ ' + str(top) + ' more' if top else ''}\x1b[0m")
            for i in range(top, min(top + visible, len(options))):
                label = _clip(options[i][1], term_cols - 6)
                if i == sel:
                    lines.append(f"  \x1b[1;36m▶ {label}\x1b[0m")
                else:
                    lines.append(f"    \x1b[90m{label}\x1b[0m")
            if len(options) > visible:
                rest = len(options) - top - visible
                lines.append(f"\x1b[90m    {'↓ ' + str(rest) + ' more' if rest > 0 else ''}\x1b[0m")
            for line in lines:
                sys.stdout.write(f"\r\x1b[2K{line}\n")
            shown_lines = len(lines)
            sys.stdout.flush()

        try:
            tty.setraw(fd)
            draw(first=True)
            while True:
                ch = sys.stdin.read(1)
                if ch in ("\r", "\n"):
                    return options[sel][0]
                if ch in ("\x03", "\x04"):
                    return None
                if ch == "\x1b":
                    ch2 = sys.stdin.read(1)
                    if ch2 == "[":
                        ch3 = sys.stdin.read(1)
                        if ch3 == "A":
                            sel = (sel - 1) % len(options)
                        elif ch3 == "B":
                            sel = (sel + 1) % len(options)
                    else:
                        return None
                draw(first=False)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)

    def _print_doctor(cfg_obj):
        rep = cfg_obj.doctor()
        ok = lambda b: "\x1b[32m● online\x1b[0m" if b else "\x1b[90m○ offline\x1b[0m"
        yes = lambda b: "\x1b[32m✓ set\x1b[0m" if b else "\x1b[90m—\x1b[0m"
        mark = lambda b, off="·": "\x1b[32m✓\x1b[0m" if b else f"\x1b[90m{off}\x1b[0m"
        print("\n\x1b[1;36m🩺 Uta Doctor — Health & Readiness Report\x1b[0m")
        print(f"  \x1b[90m{'─' * 56}\x1b[0m")
        print(f"  \x1b[1mConfig & Identity\x1b[0m")
        print(f"    Home Dir      : {rep['uta_home']}")
        print(f"    config.yaml   : {rep['config_yaml']} ({'exists' if rep['config_yaml_exists'] else 'will create on save'})")
        print(f"    SOUL.md       : {rep['soul_md']} ({'loaded' if rep['soul_exists'] else 'default'})")
        print(f"    secrets.env   : {rep['secrets_env']} ({'0600 stored' if rep['secrets_exists'] else 'none yet'})")
        print(f"    Active Model  : \x1b[36m{rep['active_provider']}/{rep['active_model']}\x1b[0m (mode: {rep['mode']})")
        print(f"    Endpoint      : {rep['base_url']}  |  Key Ready: {yes(rep['has_active_key'])}")
        print(f"\n  \x1b[1mLocal LLM Servers\x1b[0m")
        for name, alive in rep["local_endpoints"].items():
            print(f"    {name:<16}: {ok(alive)}")
        print(f"\n  \x1b[1mCloud Provider Keys\x1b[0m \x1b[90m(env + ~/.uta/secrets.env + Hayula)\x1b[0m")
        keys_line = "  ".join(
            f"{p}:{mark(has)}"
            for p, has in rep["cloud_keys"].items()
        )
        print(f"    {keys_line}")
        print(f"\n  \x1b[1mGateways, Daemon & Ecosystem\x1b[0m")
        tg = rep["gateways"]["telegram"]
        dc = rep["gateways"]["discord"]
        hy = rep["hayula"]
        print(f"    Daemon        : {ok(rep['daemon_running'])}")
        print(f"    Telegram Bot  : {'enabled' if tg['enabled'] else 'disabled'} (token: {yes(tg['has_token'])})")
        print(f"    Discord Bot   : {'enabled' if dc['enabled'] else 'disabled'} (token: {yes(dc['has_token'])})")
        print(f"    MCP Servers   : {', '.join(rep['mcp_servers']) if rep['mcp_servers'] else 'none configured'}")
        print(f"    Cron Jobs     : {rep['schedules_count']}")
        print(f"    Hayula Agents : CLI={mark(hy['cli_found'])}  SharedSecrets={mark(hy['secrets_shared'])}  MCP-Bridge={mark(hy['mcp_linked'], '· (run `uta integrate`)')}")
        print()

    def _handle_config_cli(cfg_obj, subargs: list[str]):
        import yaml
        sub = subargs[0].lower() if subargs else "show"
        if sub in ("show", "list"):
            if not cfg_obj.yaml_path.exists():
                cfg_obj.save_global()
            print(f"\x1b[1;36m📄 {cfg_obj.yaml_path}\x1b[0m\n")
            print(yaml.safe_dump(cfg_obj.to_yaml_dict(), sort_keys=False, allow_unicode=True))
            return
        if sub == "path":
            print(f"config.yaml : {cfg_obj.yaml_path}")
            print(f"settings    : {cfg_obj.yaml_path.parent / 'settings.json'}")
            print(f"SOUL.md     : {cfg_obj.soul_path}")
            print(f"secrets.env : {cfg_obj.secrets_path}")
            return
        if sub == "get" and len(subargs) >= 2:
            val = cfg_obj.get(subargs[1])
            print(yaml.safe_dump(val, sort_keys=False, allow_unicode=True).strip() if isinstance(val, (dict, list)) else val)
            return
        if sub == "set" and len(subargs) >= 3:
            k, raw_v = subargs[1], " ".join(subargs[2:])
            if raw_v.lower() in ("true", "false"):
                v: object = raw_v.lower() == "true"
            else:
                try:
                    v = int(raw_v) if raw_v.isdigit() else float(raw_v)
                except ValueError:
                    v = raw_v
            if k.upper().endswith("_KEY") or k.upper().endswith("_TOKEN"):
                p_sec = cfg_obj.set_secret(k.upper(), str(raw_v))
                print(f"✅ Stored secret {k.upper()} in {p_sec} (mode 0600)")
                return
            cfg_obj.set(k, v)
            saved = cfg_obj.save_global()
            print(f"✅ Set {k} = {v} ({saved})")
            return
        if sub == "soul":
            if len(subargs) >= 2 and subargs[1] == "edit":
                editor = os.environ.get("EDITOR", "nano")
                subprocess.run([editor, str(cfg_obj.ensure_soul())])
            else:
                print(f"\x1b[1;36m🧬 {cfg_obj.soul_path}\x1b[0m\n")
                print(cfg_obj.get_soul())
            return
        if sub == "edit":
            if not cfg_obj.yaml_path.exists():
                cfg_obj.save_global()
            editor = os.environ.get("EDITOR", "nano")
            subprocess.run([editor, str(cfg_obj.yaml_path)])
            return
        print("Usage: uta config [show | path | get <key> | set <key> <value> | edit | soul [edit]]")

    def _run_setup_wizard(cfg_obj):
        import getpass
        from config import KNOWN_PROVIDERS

        print("\n\x1b[1;36m╔══════════════════════════════════════════════════════╗\x1b[0m")
        print("\x1b[1;36m║   🐉 Uta Onboarding Wizard                           ║\x1b[0m")
        print("\x1b[1;36m╚══════════════════════════════════════════════════════╝\x1b[0m")

        prov_items = [
            ("ollama",     "🟢 Ollama (Local · Free · Private — :11434)"),
            ("lmstudio",   "🟢 LM Studio (Local OpenAI Server — :1234)"),
            ("hayula",     "🟣 Hayula Gateway (Local Averroes/SAIF — :3456)"),
            ("vllm",       "🟢 vLLM (Local High-Throughput — :8000)"),
            ("llamacpp",   "🟢 llama.cpp Server (Local GGUF — :8080)"),
            ("omlx",       "🟢 oMLX (MLX on Apple Silicon)"),
            ("mlx",        "🟢 MLX — mlx_lm.server (Apple Silicon)"),
            ("__network__","🌐 A server on another device (IP address on your network)"),
            ("anthropic",  "☁️  Anthropic Claude (claude-sonnet-4)"),
            ("gemini",     "☁️  Google Gemini (gemini-2.5-flash)"),
            ("openai",     "☁️  OpenAI (gpt-4o)"),
            ("deepseek",   "☁️  DeepSeek (deepseek-chat)"),
            ("openrouter", "☁️  OpenRouter (200+ models)"),
            ("groq",       "☁️  Groq (Ultra-fast LPU)"),
            ("mistral",    "☁️  Mistral / Codestral"),
            ("xai",        "☁️  xAI (Grok-3)"),
        ]
        cur_p = cfg_obj.get("provider", "ollama")
        def_idx = next((i for i, (k, _) in enumerate(prov_items) if k == cur_p), 0)
        chosen = _arrow_select("1/4 · Select AI Provider", prov_items, def_idx)
        if not chosen:
            print("  Cancelled.")
            return False

        if chosen == "__network__":
            import local_models
            try:
                url = input("  Server address (IP:port or URL, e.g. 192.168.1.20:11434): ").strip()
            except EOFError:
                url = ""
            srv = local_models.probe(url, timeout=3.0) if url else None
            if not srv or not srv.get("models"):
                print("\x1b[31m  ❌ No model server answered there.\x1b[0m \x1b[90mOn that device: Ollama → OLLAMA_HOST=0.0.0.0, LM Studio → Serve on Local Network, mlx/oMLX/llama.cpp → --host 0.0.0.0\x1b[0m")
                return False
            from urllib.parse import urlparse
            chosen = f"{srv['kind'].split('-')[0]}-{(urlparse(srv['base_url']).hostname or 'net').split('.')[-1]}"
            cfg_obj.add_endpoint(chosen, srv["base_url"])
            print(f"  \x1b[32m✓ Found {srv['label']} with {len(srv['models'])} models — saved as {chosen}\x1b[0m")

        cfg_obj.select_model(chosen, cfg_obj.get("model", "auto"))
        info = KNOWN_PROVIDERS.get(chosen, {})

        # Discover live models (wherever that server is actually listening), or offer defaults
        live = [m for m in cfg_obj.list_available_models() if m["provider"] == chosen]
        discovered = [m["id"] for m in live]
        live_base = {m["id"]: m.get("base_url") for m in live if not m.get("cloud")}
        def_model = info.get("default_model") or (discovered[0] if discovered else "auto")
        if discovered:
            model_opts = [(m, m + ("  ● loaded" if any(x["id"] == m and x.get("loaded") for x in live) else "")) for m in discovered] + [("__custom__", "✏️  Enter custom model name...")]
            m_pick = _arrow_select(f"2/4 · Select {chosen} Model", model_opts, 0)
            if not m_pick:
                print("  Cancelled."); return False
            if m_pick == "__custom__":
                m_in = input(f"  Model name [{def_model}]: ").strip() or def_model
            else:
                m_in = m_pick
        else:
            try:
                m_in = input(f"\n  2/4 · Model [{def_model}]: ").strip() or def_model
            except EOFError:
                m_in = def_model
        cfg_obj.select_model(chosen, m_in, live_base.get(m_in))

        # API Key (hidden input, stored in 0600 secrets.env)
        key_env = info.get("key_env")
        if key_env:
            existing = cfg_obj.get_secret(key_env)
            hint = " (already stored — Enter to keep)" if existing else ""
            try:
                k_in = getpass.getpass(f"  🔑 {key_env}{hint}: ").strip() if sys.stdin.isatty() else input(f"  🔑 {key_env}{hint}: ").strip()
            except EOFError:
                k_in = ""
            if k_in:
                sec_path = cfg_obj.set_secret(key_env, k_in)
                print(f"     \x1b[32m✓ Stored securely in {sec_path} (0600)\x1b[0m")

        # Permission mode
        mode_opts = [
            ("ask",   "🛡️  Ask before risky/shell commands (Recommended)"),
            ("allow", "⚡ Auto-allow all tools (Fastest autonomous coding)"),
            ("deny",  "🔒 Read-only mode (Block writes & shell)"),
        ]
        cur_m = cfg_obj.get("mode", "ask")
        m_idx = next((i for i, (k, _) in enumerate(mode_opts) if k == cur_m), 0)
        picked_mode = _arrow_select("3/4 · Tool Safety & Permission Policy", mode_opts, m_idx) or "ask"
        cfg_obj.set("mode", picked_mode)

        # Optional Gateways (Telegram / Discord)
        gw_opts = [
            ("skip",     "⏭️  Skip messaging gateways for now"),
            ("telegram", "📱 Configure Telegram Bot Gateway"),
            ("discord",  "💬 Configure Discord Bot Gateway"),
            ("both",     "🌐 Configure both Telegram & Discord"),
        ]
        gw_pick = _arrow_select("4/4 · Messaging Gateways", gw_opts, 0) or "skip"
        if gw_pick in ("telegram", "both"):
            t_tok = (getpass.getpass("  📱 TELEGRAM_BOT_TOKEN: ").strip() if sys.stdin.isatty() else input("  📱 TELEGRAM_BOT_TOKEN: ").strip())
            if t_tok:
                cfg_obj.set_secret("TELEGRAM_BOT_TOKEN", t_tok)
                cfg_obj.set("gateways.telegram.enabled", True)
        if gw_pick in ("discord", "both"):
            d_tok = (getpass.getpass("  💬 DISCORD_BOT_TOKEN: ").strip() if sys.stdin.isatty() else input("  💬 DISCORD_BOT_TOKEN: ").strip())
            if d_tok:
                cfg_obj.set_secret("DISCORD_BOT_TOKEN", d_tok)
                cfg_obj.set("gateways.discord.enabled", True)

        saved_path = cfg_obj.save_global()
        cfg_obj.ensure_soul()

        # Quick live reachability check
        base_url = cfg_obj.get_base_url()
        reachable = cfg_obj._check_endpoint(f"{base_url.rstrip('/')}/models") or (chosen == "ollama" and cfg_obj._check_endpoint("http://localhost:11434/api/tags"))
        status_badge = "\x1b[32m● endpoint reachable\x1b[0m" if reachable else ("\x1b[32m● key ready\x1b[0m" if cfg_obj.get_api_key() else "\x1b[33m○ offline / start server or add key\x1b[0m")

        print(f"\n  \x1b[32m✅ Saved config:\x1b[0m {saved_path}")
        print(f"  \x1b[32m🧬 Persona file:\x1b[0m {cfg_obj.soul_path}")
        print(f"  \x1b[36m🧠 Active Agent:\x1b[0m {chosen}/{m_in} ({status_badge})\n")
        return True

    def _print_welcome(ag):
        print("""\x1b[1;36m
  ██╗   ██╗████████╗ █████╗ 
  ██║   ██║╚══██╔══╝██╔══██╗
  ██║   ██║   ██║   ███████║
  ██║   ██║   ██║   ██╔══██║
  ╚██████╔╝   ██║   ██║  ██║
   ╚═════╝    ╚═╝   ╚═╝  ╚═╝\x1b[0m""")
        print(f"  \x1b[1mHey! I'm Uta\x1b[0m \x1b[90m({ag.provider}/{ag.model}) — {cwd.name}\x1b[0m")
        print(f"  \x1b[90mAsk me anything, or tell me what to build. Type / for commands.\x1b[0m\n")

    def _handle_arabic_command(args: list[str], screen_obj=None, stream_wrap=None):
        sub = args[0].lower() if args else "status"
        if sub in ("on", "off", "auto"):
            cfg.set("arabic_fix", sub)
            try:
                cfg.save_global()
            except OSError:
                pass
            active = arabic_terminal.needs_arabic_fix(sub)
            if screen_obj is not None:
                screen_obj.set_arabic(active)
            elif stream_wrap is not None:
                stream_wrap._enabled = active
            print(f"  \x1b[32m✓ Arabic terminal fix: {sub}\x1b[0m (active: {'on' if active else 'off'})")
            print("  مرحباً بك في أوتا (Uta) — الآن يمكنك قراءة العربية بوضوح في تيرمكس!")
            return
        if sub == "align":
            arg = args[1].lower() if len(args) > 1 else ""
            cur = arabic_terminal.arabic_align_enabled(cfg.get("arabic_align", True))
            val = (not cur) if arg not in ("on", "off", "true", "false", "1", "0") else arg in ("on", "true", "1")
            cfg.set("arabic_align", val)
            try:
                cfg.save_global()
            except OSError:
                pass
            if screen_obj is not None:
                screen_obj.set_arabic(screen_obj.arabic_fix, align=val)
            elif stream_wrap is not None:
                stream_wrap.align_rtl = val
            print(f"  \x1b[32m✓ Arabic RTL alignment: {'right' if val else 'left'}\x1b[0m")
            return
        if sub == "font":
            ok, msg = arabic_terminal.setup_termux_font()
            print(("  \x1b[32m✓ " if ok else "  \x1b[33m⚠ ") + msg + "\x1b[0m")
            return
        if sub == "test":
            w = max(shutil.get_terminal_size((60, 24)).columns, 20)
            align_on = arabic_terminal.arabic_align_enabled(cfg.get("arabic_align", True))
            samples = [
                "مرحباً بك في أوتا (Uta) على تيرمكس!",
                "الخطأ في ملف main.py السطر 42 — استخدم الأمر /arabic للتحكم.",
                "هذه فقرة عربية طويلة لاختبار التفاف الأسطر بشكل طبيعي من اليمين إلى اليسار.",
            ]
            for s in samples:
                if screen_obj is not None or stream_wrap is not None:
                    print(s)
                else:
                    for row in arabic_terminal.format_rows(s, w, align_rtl=align_on):
                        print(row)
            return
        # Default: show status + live preview
        cfg_mode = str(cfg.get("arabic_fix", "auto"))
        active = arabic_terminal.needs_arabic_fix(cfg_mode)
        align_on = arabic_terminal.arabic_align_enabled(cfg.get("arabic_align", True))
        env_ov = os.environ.get("UTA_ARABIC_FIX") or os.environ.get("UTA_RTL")
        print(f"  \x1b[1mArabic Terminal Support\x1b[0m")
        print(f"    Termux detected : {'yes' if arabic_terminal.is_termux() else 'no'}")
        print(f"    Native BiDi env : {'yes (auto-passthrough)' if arabic_terminal.has_native_terminal_bidi() else 'no'}")
        print(f"    Mode            : {cfg_mode}" + (f" (env override: {env_ov})" if env_ov else ""))
        print(f"    Active          : {'on (shaping + BiDi)' if active else 'off (native terminal BiDi)'}")
        print(f"    RTL alignment   : {'right' if align_on else 'left'}")
        print("    Commands        : /arabic on | off | auto | align [on|off] | font | test")
        print("    Tip             : If you see boxes (□□□), run `/arabic font` (or use `uta --web`).")
        print("    Preview         :")
        if screen_obj is not None or stream_wrap is not None:
            print("    مرحباً بك في أوتا (Uta) — اختبار العربية في تيرمكس 100%")
        else:
            w = max(shutil.get_terminal_size((60, 24)).columns, 20)
            for row in arabic_terminal.format_rows("مرحباً بك في أوتا (Uta) — اختبار العربية في تيرمكس 100%", w, align_rtl=align_on):
                print(row)

    if a.doctor:
        _print_doctor(cfg)
        return

    if a.config:
        _handle_config_cli(cfg, a.task or [])
        return

    if a.arabic:
        _handle_arabic_command(a.task or [])
        return

    if a.setup:
        _run_setup_wizard(cfg)
        return

    if a.menu:
        _interactive_menu(cwd, UTA_DIR)
        return

    _arabic_on = arabic_terminal.needs_arabic_fix(cfg.get("arabic_fix", "auto"))
    _arabic_align = arabic_terminal.arabic_align_enabled(cfg.get("arabic_align", True))

    def _run_turn_with_live_ui(ag_obj, prompt_str: str, screen_obj=None, arabic_fix: bool = False):
        """Stream an agent turn with ephemeral live activity that clears itself when done."""
        import cli_screen as _cs

        spinner = None
        if screen_obj is None and sys.stdout.isatty():
            spinner = _cs.LiveSpinner(arabic_fix=arabic_fix)
            spinner.start("Thinking")

        def _set_act(text: str, detail: str = "", reset_timer: bool = False):
            if screen_obj is not None:
                screen_obj.set_activity(text, detail=detail, reset_timer=reset_timer)
            elif spinner is not None:
                spinner.update(text, detail=detail, reset_timer=reset_timer)

        def _clear_act():
            if screen_obj is not None:
                screen_obj.set_activity("")
            elif spinner is not None:
                spinner.clear()

        started_stream = False
        first_tok = last_tok = 0.0
        streamed = 0
        final_text = ""
        try:
            for ev in ag_obj.run_events(prompt_str, reset=False):
                et = ev.get("type")
                if et == "status":
                    phase = ev.get("phase", "")
                    if phase == "streaming":
                        _clear_act()
                    else:
                        _set_act(str(ev.get("text") or "Thinking"))
                elif et == "stream":
                    if not started_stream:
                        _clear_act()
                        started_stream = True
                    chunk = ev.get("content", "")
                    last_tok = time.time()
                    first_tok = first_tok or last_tok
                    streamed += len(chunk)
                    print(chunk, end="", flush=True)
                elif et == "tool_start":
                    if started_stream:
                        print()
                        started_stream = False
                    action = str(ev.get("action") or f"Running {ev.get('name', 'tool')}")
                    _set_act(action, detail="", reset_timer=True)
                elif et == "tool_progress":
                    pline = str(ev.get("line") or "").strip()
                    if pline:
                        cur_act = (
                            screen_obj.activity
                            if screen_obj is not None
                            else (spinner.text if spinner is not None else "")
                        )
                        _set_act(cur_act or f"Running {ev.get('name', 'tool')}", detail=pline[:90])
                elif et == "tool_result":
                    _clear_act()
                    res_txt = str(ev.get("result") or "")
                    summary = str(ev.get("summary") or f"Completed {ev.get('name', 'tool')}")
                    dur = float(ev.get("duration") or 0.0)
                    status, reason = _classify_tool_result(res_txt)
                    if status == "error":
                        mark = "\x1b[31m✗\x1b[0m"
                    elif status == "skipped":
                        mark = "\x1b[33m⚠\x1b[0m"
                    else:
                        mark = "\x1b[32m✓\x1b[0m"
                    meta = f"{reason}, {dur:.1f}s" if reason else f"{dur:.1f}s"
                    print(f"  {mark} \x1b[90m{summary} ({meta})\x1b[0m")
                elif et == "done":
                    _clear_act()
                    final_text = str(ev.get("content") or "")
                    if not started_stream and final_text:
                        print(final_text)
                    elif started_stream:
                        print()
                elif et == "error":
                    _clear_act()
                    msg = str(ev.get("message"))
                    print(f"\x1b[31m❌ {msg}\x1b[0m")
                    ml = msg.lower()
                    if any(w in ml for w in ("context length", "context window", "maximum context",
                                              "too many tokens", "prompt is too long", "context_length_exceeded")):
                        print("\x1b[31m  ⚠ Tokens exceeded: the chat is bigger than this model can take. "
                              "/clear to start fresh, or Ctrl+P for a bigger model.\x1b[0m")
        finally:
            if spinner is not None:
                spinner.stop()
            elif screen_obj is not None:
                screen_obj.set_activity("")
        return final_text, first_tok, last_tok, streamed

    if a.task:
        if _arabic_on and sys.stdout.isatty():
            sys.stdout = arabic_terminal.ArabicStreamWrapper(sys.stdout, align_rtl=_arabic_align)
        from core import Agent
        ag = Agent(cwd=cwd, mode=mode, cfg=cfg)
        task_str = " ".join(a.task)
        if a.quiet:
            print(ag.run(task_str))
        else:
            _run_turn_with_live_ui(ag, task_str, screen_obj=None, arabic_fix=_arabic_on)
    else:
        from core import Agent
        ag = Agent(cwd=cwd, mode="allow" if a.interactive else mode, cfg=cfg)

        _CLI_SLASH = [
            ("/setup", "Onboarding wizard (provider, model, keys, gateways)"),
            ("/doctor", "Health check (LLMs, keys, gateways, MCP, Hayula)"),
            ("/config", "View ~/.uta/config.yaml settings"),
            ("/soul", "View or customize ~/.uta/SOUL.md persona"),
            ("/arabic", "Termux Arabic shaping & BiDi (on | off | auto | align | font)"),
            ("/model", "Pick a model (or press Ctrl+P)"),
            ("/models", "List models on every server Uta can reach"),
            ("/endpoint ", "Add / list / scan model servers on your network"),
            ("/auto", "Auto-approve tool actions on/off (asks once, then stops asking)"),
            ("/tokens", "Tokens, time and how full the model's context is"),
            ("/queue ", "View, clear, or add queued messages (/queue clear | <text>)"),
            ("/abort", "Stop current task or clear queued messages (Esc / Ctrl+C while busy)"),
            ("/wait ", "Pause for N seconds (default 5, Ctrl+C to cancel)"),
            ("/tools", "List registered agent tools"),
            ("/hayula ", "Delegate task to Hayula Agents"),
            ("/integrate", "Connect Uta MCP tools into Hayula Agents"),
            ("/clear", "Reset conversation history"),
            ("/web", "Launch Web IDE"),
            ("/tui", "Launch Terminal UI"),
            ("/menu", "Open arrow-key launcher menu"),
            ("/help", "Show help"),
        ]

        import cli_screen
        screen = (
            cli_screen.PinnedScreen(_CLI_SLASH, arabic_fix=_arabic_on, arabic_align=_arabic_align)
            if cli_screen.supported()
            else None
        )
        classic_ar_wrap = None
        if screen is None and sys.stdout.isatty():
            classic_ar_wrap = arabic_terminal.ArabicStreamWrapper(sys.stdout, align_rtl=_arabic_align)
            classic_ar_wrap._enabled = _arabic_on
            sys.stdout = classic_ar_wrap

        def _titles(live: bool = False):
            title = f"({ag.provider}/{ag.model}) — {cwd.name}"
            home = str(Path.home())
            where = "~" + str(cwd)[len(home):] if str(cwd).startswith(home) else str(cwd)
            parts = [f"{ag.provider}/{ag.model}"]
            ctx = _ctx_text(short=True, live=live)
            if ctx:
                parts.append(ctx)
            parts.append(f"⏱ {_fmt_dur(time.time() - ag.cost.start_time)}")
            if ag.cost.prompt_tokens or ag.cost.completion_tokens:
                parts.append(f"↑{_k(ag.cost.prompt_tokens)} ↓{_k(ag.cost.completion_tokens)}")
            if ag.perm.mode == "allow":
                parts.append("⚡ auto-approve")
            parts += ["ctrl+p model", "/ commands", "ctrl+c quit", where]
            return title, " · ".join(parts)

        def _k(n: int) -> str:
            return f"{n / 1000:.1f}k" if n >= 1000 else str(n)

        def _fmt_dur(secs: float) -> str:
            total = max(0, int(secs))
            if total < 60:
                return f"{total}s"
            m, s = divmod(total, 60)
            if m < 60:
                return f"{m}m {s:02d}s"
            h, m = divmod(m, 60)
            return f"{h}h {m:02d}m"

        def _ctx_text(short: bool = False, live: bool = False) -> str:
            used = ag.context_tokens() if len(ag.msg) > 1 else 0
            if live:
                win = ag.__dict__.get("_ctx_cache", {}).get((ag.provider, ag.model))
            else:
                win = ag.context_window()
            if not used and not short:
                return f"context empty{f' / {_k(win)}' if win else ''}"
            if not used:
                return ""
            if win:
                return f"ctx {_k(used)}/{_k(win)} ({used * 100 // win}%)"
            return f"ctx ~{_k(used)}"

        def _print_usage(elapsed: float, d_in: int, d_out: int, est_out: int, gen_time: float):
            out = d_out or est_out
            sess = _fmt_dur(time.time() - ag.cost.start_time)
            bits = [f"⏱ {elapsed:.1f}s (session {sess})"]
            if d_in:
                bits.append(f"↑ {_k(d_in)} in")
            if out:
                bits.append(f"↓ {'' if d_out else '~'}{_k(out)} out")
                if gen_time > 0.3:
                    bits.append(f"{out / gen_time:.0f} tok/s")
            used, win = ag.context_tokens(), ag.context_window()
            color = "\x1b[90m"
            if win:
                pct = used * 100 // win
                bits.append(f"context {_k(used)} / {_k(win)} ({pct}%)")
                if pct >= 100:
                    color = "\x1b[31m"
                elif pct >= 80:
                    color = "\x1b[33m"
            else:
                bits.append(f"context ~{_k(used)}")
            print(f"{color}  {' · '.join(bits)}\x1b[0m")
            if win and used > win:
                tip = ("raise it with OLLAMA_CONTEXT_LENGTH=32768 before `ollama serve`, "
                       if ag.provider == "ollama" else "")
                print(f"\x1b[31m  ⚠ Tokens exceeded: this chat is ~{_k(used)} tokens but {ag.model} holds {_k(win)}, "
                      f"so it can no longer see the start.\x1b[0m")
                print(f"\x1b[90m    /clear to start fresh, {tip}or Ctrl+P for a model with a bigger window.\x1b[0m")
            elif win and used > win * 0.8:
                print("\x1b[33m  ⚠ Context almost full — older messages get summarised soon. /clear starts fresh.\x1b[0m")

        def _screen_approve(cmd: str, level: str) -> bool:
            """Approval card in the pinned screen: one key, no Enter needed."""
            from perm_cards import Approval, render_card
            try:
                card = render_card(Approval(tool=(cmd.split()[0].rstrip(":") if cmd.split() else "bash"),
                                            level=level, command=cmd)).rsplit("\n", 1)[0]
            except Exception:
                card = f"⚠️ [{level}] {cmd[:120]}"
            print("\n" + card)
            print("  \x1b[1my\x1b[0m/Enter yes once · \x1b[1mA\x1b[0m always this · "
                  "\x1b[1m!\x1b[0m auto-approve everything · \x1b[1mn\x1b[0m no · \x1b[1mN\x1b[0m never this")
            while True:
                k = screen.ask_key("Approve?  y yes · A always · ! auto-approve all · n no · N never")
                k = {"\r": "", "\n": "", "esc": "n"}.get(k, k)
                choice = ag.perm.CHOICES.get(k)
                if choice:
                    break
            said = {
                "once": "\x1b[32m  ✓ allowed\x1b[0m",
                "always": "\x1b[32m  ✓ allowed — won't ask again for this command\x1b[0m",
                "auto": "\x1b[32m  ⚡ auto-approve on — won't ask again this session (/auto off to undo)\x1b[0m",
                "deny": "\x1b[31m  ✗ denied\x1b[0m",
                "never": "\x1b[31m  ✗ denied — will refuse this command from now on\x1b[0m",
            }[choice]
            print(said)
            ok = ag.perm.apply(cmd, choice)
            if choice == "auto":
                screen.set_title(*_titles())
            return ok

        def _repair_history():
            """After Ctrl+C mid-task: every tool call needs a reply or the next request fails."""
            for i in range(len(ag.msg) - 1, 0, -1):
                m = ag.msg[i]
                if m.get("role") == "assistant" and m.get("tool_calls"):
                    have = {x.get("tool_call_id") for x in ag.msg[i + 1:] if x.get("role") == "tool"}
                    for tc in m["tool_calls"]:
                        if tc.get("id") not in have:
                            ag.msg.append({"role": "tool", "tool_call_id": tc.get("id"),
                                           "content": "(stopped by the user)"})
                    return
                if m.get("role") == "user":
                    return

        if screen:
            ag.perm.on_approve = _screen_approve
            t_title, t_status = _titles()
            screen.set_status_provider(lambda: _titles(live=True)[1])
            screen.start(t_title, "Ask me anything, or tell me what to build. Type / for commands.", t_status)
        else:
            _print_welcome(ag)

        def _leave_screen():
            if screen:
                screen.end_work()
                screen.stop()
                ag.perm.on_approve = None

        def _read_prompt() -> str:
            if screen:
                return screen.read()
            if not sys.stdin.isatty():
                return input("\x1b[1;36m❯\x1b[0m ")
            try:
                import tty, termios
            except ImportError:
                from win_compat import tty, termios
            fd = sys.stdin.fileno()
            old = termios.tcgetattr(fd)
            buf = ""
            sel = 0
            shown_lines = 0

            raw_out = getattr(sys.stdout, "_real", sys.stdout)

            def redraw():
                nonlocal shown_lines
                # Clear previously drawn menu lines below
                if shown_lines > 0:
                    raw_out.write("\x1b[s")
                    for _ in range(shown_lines):
                        raw_out.write("\n\x1b[2K")
                    raw_out.write("\x1b[u")
                    shown_lines = 0
                ar_active = bool(classic_ar_wrap and classic_ar_wrap._enabled)
                disp = (
                    arabic_terminal.format_inline(buf)
                    if (ar_active and arabic_terminal.has_arabic(buf))
                    else buf
                )
                raw_out.write(f"\r\x1b[2K\x1b[1;36m❯\x1b[0m {disp}")
                if buf.startswith("/") and " " not in buf:
                    matches = [c for c in _CLI_SLASH if c[0].startswith(buf.lower())]
                    if matches:
                        idx = sel % len(matches)
                        raw_out.write("\x1b[s")
                        for i, (cmd, desc) in enumerate(matches):
                            marker = "\x1b[1;36m▶\x1b[0m" if i == idx else " "
                            hl = "\x1b[36m" if i == idx else "\x1b[90m"
                            raw_out.write(f"\n\x1b[2K  {marker} {hl}{cmd:<10}\x1b[0m \x1b[90m{desc}\x1b[0m")
                        shown_lines = len(matches)
                        raw_out.write("\x1b[u")
                raw_out.flush()

            try:
                tty.setraw(fd)
                redraw()
                while True:
                    ch = sys.stdin.read(1)
                    if ch in ("\r", "\n"):
                        # If user typed just '/' or partial match and pressed Enter, complete or submit
                        if buf.startswith("/") and " " not in buf:
                            matches = [c for c in _CLI_SLASH if c[0].startswith(buf.lower())]
                            if matches and buf not in [m[0].strip() for m in matches]:
                                buf = matches[sel % len(matches)][0]
                                if buf.endswith(" "):
                                    redraw()
                                    continue
                        if shown_lines > 0:
                            raw_out.write("\x1b[s")
                            for _ in range(shown_lines):
                                raw_out.write("\n\x1b[2K")
                            raw_out.write("\x1b[u")
                        _cols = min(shutil.get_terminal_size((80, 24)).columns, 72)
                        ar_active = bool(classic_ar_wrap and classic_ar_wrap._enabled)
                        disp_echo = (
                            arabic_terminal.format_inline(buf)
                            if (ar_active and arabic_terminal.has_arabic(buf))
                            else buf
                        )
                        raw_out.write(f"\r\x1b[2K\x1b[2m{'─' * _cols}\x1b[0m\n\x1b[1;96m❯ {disp_echo}\x1b[0m\n")
                        raw_out.flush()
                        return buf
                    elif ch == "\x03":
                        raise KeyboardInterrupt
                    elif ch == "\x04" and not buf:
                        raise EOFError
                    elif ch in ("\x7f", "\b"):
                        if buf:
                            buf = buf[:-1]
                            sel = 0
                    elif ch == "\t":
                        if buf.startswith("/") and " " not in buf:
                            matches = [c for c in _CLI_SLASH if c[0].startswith(buf.lower())]
                            if matches:
                                buf = matches[sel % len(matches)][0]
                                sel = 0
                    elif ch == "\x1b":
                        ch2 = sys.stdin.read(1)
                        if ch2 == "[":
                            ch3 = sys.stdin.read(1)
                            if buf.startswith("/") and " " not in buf:
                                matches = [c for c in _CLI_SLASH if c[0].startswith(buf.lower())]
                                if matches:
                                    if ch3 == "A":
                                        sel = (sel - 1) % len(matches)
                                    elif ch3 == "B":
                                        sel = (sel + 1) % len(matches)
                    elif ch >= " ":
                        buf += ch
                        sel = 0
                    redraw()
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old)

        # ── model picking & network endpoints ─────────────────────────────

        from urllib.parse import urlparse
        import local_models

        def _host(m):
            return "cloud" if m.get("cloud") else urlparse(m.get("base_url") or "").netloc

        def _model_options():
            print("\x1b[90m  looking for models…\x1b[0m", flush=True)
            models = cfg.list_available_models()
            opts, cur = [], 0
            for m in models:
                is_cur = m["provider"] == ag.provider and m["id"] == ag.model
                tags = (["● loaded"] if m.get("loaded") else []) + (["✓ current"] if is_cur else [])
                detail = f"{m.get('server', m['provider'])} · {_host(m)}" + (f"   {' '.join(tags)}" if tags else "")
                if is_cur:
                    cur = len(opts)
                opts.append((("model", m), m["id"], detail))
            opts.append((("add", None), "+ Add a server on another device…", "IP address or URL, e.g. 192.168.1.20:11434"))
            opts.append((("scan", None), "⌕ Scan my network for model servers", "checks common ports on every device nearby"))
            return opts, cur

        def _choose(title, opts, cur=0, initial=""):
            if screen and screen.active:
                return screen.pick(title, opts, cur, initial=initial)
            words = initial.lower().split()
            shown = [o for o in opts if all(w in f"{o[1]} {o[2]}".lower() for w in words)] or opts
            plain = [(i, f"{o[1]}  \x1b[90m{o[2]}\x1b[0m") for i, o in enumerate(shown)]
            idx = _arrow_select(title, plain, min(cur, len(plain) - 1) if not words else 0)
            return None if idx is None else shown[idx][0]

        def _switch_to(m):
            if m.get("cloud"):
                key_env = KNOWN_PROVIDERS.get(m["provider"], {}).get("key_env")
                if key_env and not cfg.get_secret(key_env):
                    print(f"\x1b[33m⚠️  {m['provider']} needs {key_env}. Run /setup to add the key.\x1b[0m")
                    return
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()):  # the agent prints its own "🧠 …" line
                ag.set_model(m["id"], m["provider"], base_url=None if m.get("cloud") else m.get("base_url"))
            try:
                cfg.save_global()
            except OSError:
                pass
            where = _host(m)
            note = "" if m.get("loaded") or m.get("cloud") else "  \x1b[90m(loads on first message)\x1b[0m"
            print(f"\x1b[36m🧠 Now using {ag.model}\x1b[0m \x1b[90mon {m.get('server', m['provider'])} · {where}\x1b[0m{note}")

        def _model_command(query: str):
            # exact "provider/model" keeps working, e.g. /model ollama/qwen3:32b
            if "/" in query and " " not in query:
                prov, mod = query.split("/", 1)
                if prov in KNOWN_PROVIDERS or prov in cfg.get_endpoints():
                    _switch_to({"provider": prov, "id": mod, "cloud": prov in KNOWN_PROVIDERS and bool(KNOWN_PROVIDERS[prov].get("key_env")),
                                "base_url": cfg.get_endpoints().get(prov, {}).get("base_url"), "server": prov})
                    return
            opts, cur = _model_options()
            if query:
                words = query.lower().split()
                hits = [o for o in opts if o[0][0] == "model" and all(w in f"{o[1]} {o[2]}".lower() for w in words)]
                exact = [o for o in hits if o[1].lower() == query.lower()]
                if len(exact) == 1 or len(hits) == 1:
                    _switch_to((exact or hits)[0][0][1])
                    return
            if len(opts) == 2:
                print("\x1b[33m  No models found.\x1b[0m Start Ollama / LM Studio / oMLX / mlx_lm.server, or add a server on another device.")
            choice = _choose("model ❯", opts, cur, initial=query)
            if not choice:
                return
            kind, m = choice
            if kind == "model":
                _switch_to(m)
            elif kind == "add":
                _endpoint_add([])
            elif kind == "scan":
                _endpoint_scan()

        def _print_models():
            print("\x1b[90m  looking for models…\x1b[0m", flush=True)
            models = cfg.list_available_models()
            if not models:
                print("  (none found — start Ollama / LM Studio / oMLX / mlx_lm.server, or /endpoint add <ip:port>)")
                return
            groups = {}
            for m in models:
                groups.setdefault((m.get("server", m["provider"]), _host(m)), []).append(m)
            for (server, host), ms in groups.items():
                print(f"  \x1b[1m{server}\x1b[0m \x1b[90m{host}\x1b[0m")
                for m in ms:
                    cur = m["provider"] == ag.provider and m["id"] == ag.model
                    flags = ("  \x1b[32m● loaded\x1b[0m" if m.get("loaded") else "") + ("  \x1b[36m✓ current\x1b[0m" if cur else "")
                    print(f"    {m['id']}{flags}")
            print("\x1b[90m  Switch with Ctrl+P or /model <name>\x1b[0m")

        def _endpoint_name_ok(name):
            return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", name)) and name not in KNOWN_PROVIDERS

        def _endpoint_add(args, srv=None):
            import getpass
            url = args[0] if args else (srv["base_url"] if srv else "")
            if not url:
                try:
                    url = input("  Server address (IP:port or URL, e.g. 192.168.1.20:11434): ").strip()
                except EOFError:
                    return
                if not url:
                    return
            base = local_models.normalize_base_url(url)
            print(f"\x1b[90m  checking {base} …\x1b[0m", flush=True)
            found = srv or local_models.probe(base, timeout=3.0)
            key_env = None
            if found and found.get("error") == "needs an API key":
                try:
                    key = getpass.getpass("  🔑 This server wants an API key: ").strip()
                except EOFError:
                    key = ""
                if not key:
                    return
                key_env = "UTA_ENDPOINT_KEY_" + re.sub(r"[^A-Z0-9]", "_", urlparse(base).netloc.upper())
                cfg.set_secret(key_env, key)
                found = local_models.probe(base, api_key=key, timeout=3.0)
            if not found or not found.get("models"):
                print(f"\x1b[31m  ❌ No model server answered at {base}\x1b[0m")
                print("\x1b[90m     On that device, make sure the server accepts network connections:\x1b[0m")
                print("\x1b[90m       Ollama     → set OLLAMA_HOST=0.0.0.0 and restart Ollama\x1b[0m")
                print("\x1b[90m       LM Studio  → Developer tab → enable “Serve on Local Network”\x1b[0m")
                print("\x1b[90m       mlx_lm / oMLX / llama.cpp → start with --host 0.0.0.0\x1b[0m")
                return
            host = urlparse(base).hostname or "server"
            default_name = f"{found['kind'].split('-')[0]}-{host.split('.')[-1]}"
            name = args[1] if len(args) > 1 else ""
            if not name:
                try:
                    name = input(f"  Name for this server [{default_name}]: ").strip() or default_name
                except EOFError:
                    name = default_name
            if not _endpoint_name_ok(name):
                print("\x1b[31m  ❌ Use letters, numbers, - or _ (and not a built-in provider name).\x1b[0m")
                return
            cfg.add_endpoint(name, found["base_url"], key_env)
            cfg.save_global()
            print(f"\x1b[32m  ✓ Saved {name}\x1b[0m → {found['label']} at {found['base_url']} · {len(found['models'])} models")
            opts = [(("model", {"provider": name, "id": m["id"], "base_url": found["base_url"],
                                 "loaded": m["loaded"], "server": f"{found['label']} @ {name}"}),
                     m["id"], ("● loaded" if m["loaded"] else "")) for m in found["models"]]
            choice = _choose(f"{name} ❯", opts)
            if choice:
                _switch_to(choice[1])

        def _endpoint_scan():
            ip = local_models.local_ipv4()
            if not ip:
                print("\x1b[31m  ❌ Not connected to a local network.\x1b[0m")
                return
            net = ".".join(ip.split(".")[:3]) + ".0/24"
            print(f"\x1b[90m  scanning {net} on ports {', '.join(map(str, local_models.LAN_PORTS))} (takes a few seconds)…\x1b[0m", flush=True)
            found = local_models.scan_lan()
            known = {ep["base_url"] for ep in cfg.get_endpoints().values()}
            found = [f for f in found if f.get("models")]
            if not found:
                print("  No model servers found on the network.")
                print("\x1b[90m  A server on another device must accept network connections (Ollama: OLLAMA_HOST=0.0.0.0, LM Studio: Serve on Local Network).\x1b[0m")
                return
            opts = [(f, f"{f['label']} @ {urlparse(f['base_url']).netloc}",
                     f"{len(f['models'])} models" + ("  (already saved)" if f["base_url"] in known else ""))
                    for f in found]
            choice = _choose("add ❯", opts)
            if choice:
                _endpoint_add([], srv=choice)

        def _endpoint_command(args):
            sub = args[0].lower() if args else "list"
            if sub == "add":
                _endpoint_add(args[1:])
            elif sub in ("rm", "remove", "delete"):
                if len(args) < 2:
                    print("  Usage: /endpoint remove <name>")
                elif cfg.remove_endpoint(args[1]):
                    cfg.save_global()
                    print(f"  ✓ Removed {args[1]}")
                else:
                    print(f"  No endpoint named {args[1]}")
            elif sub == "scan":
                _endpoint_scan()
            elif sub in ("list", "ls"):
                eps = cfg.get_endpoints()
                if not eps:
                    print("  No servers on other devices yet. Add one: /endpoint add 192.168.1.20:11434  (or /endpoint scan)")
                    return
                for name, ep in eps.items():
                    key = cfg.get_secret(ep["key_env"]) if ep.get("key_env") else None
                    srv = local_models.probe(ep["base_url"], api_key=key, timeout=2.0)
                    state = f"\x1b[32m● online\x1b[0m · {len(srv['models'])} models" if srv and srv.get("models") else "\x1b[90m○ offline\x1b[0m"
                    print(f"  {name:<14} {ep['base_url']:<34} {state}")
            else:
                print("  Usage: /endpoint add <ip:port|url> [name] · /endpoint list · /endpoint remove <name> · /endpoint scan")

        while True:
            if screen and screen.active:
                screen.set_title(*_titles())
            try:
                t = _read_prompt().strip()
                if not t:
                    continue
                low = t.lower()
                if low in ("quit", "exit", "q", "/exit", "/quit"):
                    _leave_screen()
                    print("\x1b[90m👋 Bye!\x1b[0m")
                    break
                if low in ("help", "/help"):
                    print("  /setup          Arrow-key onboarding wizard (provider, model, keys, gateways)")
                    print("  /doctor         Health check (local LLMs, keys, gateways, MCP, Hayula)")
                    print("  /config         Show ~/.uta/config.yaml settings")
                    print("  /soul           Show ~/.uta/SOUL.md persona (or `/soul edit`)")
                    print("  /arabic         Termux Arabic shaping & BiDi (/arabic on|off|auto|align|font|test)")
                    print("  /model          Pick a model from every server Uta can reach (or Ctrl+P)")
                    print("  /model <text>   Switch by name, or open the picker filtered (e.g. /model qwen)")
                    print("  /models         List models grouped by server")
                    print("  /endpoint add <url> [name]   Add a server on another device (e.g. 192.168.1.20:11434)")
                    print("  /endpoint list | remove <name> | scan")
                    print("  /auto [on|off]  Auto-approve tool actions (or press ! at an approval)")
                    print("  /tokens         Tokens used, time, and how full the context is")
                    print("  /queue [text]   View, clear (`/queue clear`), or add queued text")
                    print("  /abort          Stop current task or clear queued messages")
                    print("  /wait [sec]     Pause for N seconds (default 5)")
                    print("  While Uta works you can keep typing: Enter queues it, Esc/Ctrl+C aborts")
                    print("  /tools          List registered tools")
                    print("  /hayula <task>  Delegate task to Hayula Agents")
                    print("  /integrate      Connect Uta MCP tools into Hayula Agents")
                    print("  /clear          Reset conversation history")
                    print("  /web            Launch Web IDE")
                    print("  /tui            Launch Terminal UI")
                    print("  /menu           Open arrow-key launcher menu")
                    print("  exit            Quit Uta")
                    continue
                if low == "/doctor":
                    _print_doctor(cfg)
                    continue
                if low == "/config" or low.startswith("/config "):
                    parts = t.split()[1:]
                    _handle_config_cli(cfg, parts)
                    continue
                if low == "/soul" or low.startswith("/soul "):
                    parts = ["soul"] + t.split()[1:]
                    _handle_config_cli(cfg, parts)
                    continue
                if low == "/arabic" or low.startswith("/arabic "):
                    parts = t.split()[1:]
                    _handle_arabic_command(parts, screen_obj=screen, stream_wrap=classic_ar_wrap)
                    continue
                if low == "/integrate":
                    _integrate_hayula()
                    continue
                if low.startswith("/hayula "):
                    htask = t[8:].strip()
                    if htask:
                        print(f"\x1b[36m🐉 Hayula Agents → {htask}\x1b[0m")
                        print(ag.tools.hayula_run(task=htask))
                    continue
                if low == "/clear":
                    ag.reset_history()
                    print("\x1b[90m↺ Conversation cleared.\x1b[0m")
                    continue
                if low == "/setup":
                    if _run_setup_wizard(cfg):
                        ag.set_model(cfg.get("model"), cfg.get("provider"), base_url=cfg.get("base_url"))
                        ag.perm.mode = cfg.get("mode", ag.perm.mode)
                        print(f"\x1b[36m🧠 Active: {ag.provider}/{ag.model}\x1b[0m")
                    continue
                if low == "/models":
                    _print_models()
                    continue
                if low == "/model" or low.startswith("/model "):
                    _model_command(t[6:].strip())
                    continue
                if low == "/endpoint" or low.startswith("/endpoint "):
                    _endpoint_command(t.split()[1:])
                    continue
                if low == "/auto" or low.startswith("/auto "):
                    arg = low[5:].strip()
                    on = (ag.perm.mode != "allow") if arg not in ("on", "off") else arg == "on"
                    ag.perm.mode = "allow" if on else "ask"
                    print("\x1b[32m⚡ Auto-approve ON — tool actions run without asking (/auto off to stop)\x1b[0m" if on
                          else "\x1b[36m🛡  Auto-approve OFF — Uta asks before running commands\x1b[0m")
                    continue
                if low == "/tokens":
                    c = ag.cost
                    print(f"  Session: ↑ {_k(c.prompt_tokens)} in · ↓ {_k(c.completion_tokens)} out · "
                          f"⏱ {_fmt_dur(time.time() - c.start_time)} · "
                          + ("free (local model)" if ag.is_local() else f"${c.total_cost:.4f}"))
                    print(f"  {_ctx_text()}")
                    continue
                if low in ("/abort", "/stop"):
                    if screen and screen._queued:
                        n_q = len(screen._queued)
                        screen._queued.clear()
                        print(f"\x1b[33m⏹ Cleared {n_q} queued message(s).\x1b[0m")
                    else:
                        print("\x1b[90m  Nothing running (press Esc or Ctrl+C while Uta is working to abort).\x1b[0m")
                    continue
                if low == "/queue" or low.startswith("/queue "):
                    arg = t[6:].strip()
                    if not screen:
                        print("\x1b[90m  Queue is only available in the interactive pinned screen.\x1b[0m")
                    elif arg.lower() == "clear":
                        n_q = len(screen._queued)
                        screen._queued.clear()
                        print(f"\x1b[33m⏹ Cleared {n_q} queued message(s).\x1b[0m")
                    elif arg:
                        item = arg[4:].strip() if arg.lower().startswith("add ") else arg
                        if item:
                            screen._queued.append(item)
                            print(f"\x1b[36m  Queued ({len(screen._queued)}):\x1b[0m {item}")
                    elif not screen._queued:
                        print("\x1b[90m  Queue is empty. Type while Uta works and press Enter, or `/queue <text>`.\x1b[0m")
                    else:
                        for idx_q, q_item in enumerate(screen._queued, 1):
                            print(f"  {idx_q}. {q_item}")
                    continue
                if low == "/wait" or low.startswith("/wait "):
                    arg = t[5:].strip()
                    try:
                        secs = max(1, min(300, int(float(arg)))) if arg else 5
                    except ValueError:
                        print("\x1b[33m  Usage: /wait [seconds]\x1b[0m")
                        continue
                    print(f"\x1b[90m⏳ Waiting {secs}s… (Ctrl+C to cancel)\x1b[0m", flush=True)
                    try:
                        time.sleep(secs)
                        print("\x1b[90m✓ Wait complete.\x1b[0m")
                    except KeyboardInterrupt:
                        print("\x1b[33m⏹ Wait cancelled.\x1b[0m")
                    continue
                if low == "/tools":
                    print(ag.tools.list_tools())
                    continue
                if low == "/menu":
                    _leave_screen()
                    _interactive_menu(cwd, UTA_DIR)
                    return
                if low == "/web":
                    _leave_screen()
                    a.web = True
                    _run_web_api(a, UTA_DIR, sys.executable)
                    return
                if low == "/tui":
                    _leave_screen()
                    from tui import UtaTUI
                    UtaTUI(cwd=cwd).run()
                    return

                print()
                t0 = time.time()
                first_tok = last_tok = 0.0
                streamed = 0
                in0, out0 = ag.cost.prompt_tokens, ag.cost.completion_tokens
                if screen:
                    screen.begin_work()
                try:
                    _, first_tok, last_tok, streamed = _run_turn_with_live_ui(
                        ag, t, screen_obj=screen, arabic_fix=_arabic_on
                    )
                except KeyboardInterrupt:
                    print()
                    print("\x1b[33m⏹ Stopped. (Ctrl+C again at an empty prompt quits)\x1b[0m")
                    _repair_history()
                finally:
                    if screen:
                        screen.end_work()
                gen = (last_tok - first_tok) if first_tok else 0.0
                _print_usage(time.time() - t0, ag.cost.prompt_tokens - in0,
                             ag.cost.completion_tokens - out0, streamed // 4, gen)
            except (KeyboardInterrupt, EOFError):
                _leave_screen()
                print("\n\x1b[90m👋 Bye!\x1b[0m")
                break
            except Exception as e:  # keep the session alive when one command fails
                import traceback
                print(f"\x1b[31m❌ {type(e).__name__}: {e}\x1b[0m")
                if os.environ.get("UTA_DEBUG"):
                    traceback.print_exc()
                else:
                    print("\x1b[90m   (set UTA_DEBUG=1 for the full traceback)\x1b[0m")


if __name__ == "__main__":
    main()
