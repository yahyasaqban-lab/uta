#!/usr/bin/env python3
"""
Uta v6 — AI Coding Agent Platform (Cursor + Gemini fusion)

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

import os, sys, subprocess, re
from pathlib import Path

# Add uta directory to path
UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from config import Config


def _run_web_api(a, uta_dir, python):
    """Start API server and optionally the web GUI."""
    import subprocess, time

    api_proc = subprocess.Popen(
        [python, str(uta_dir / "server" / "launch.py")],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    time.sleep(2)

    if a.web:
        web_proc = subprocess.Popen(
            ["npm", "run", "dev"],
            cwd=str(uta_dir / "web"),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        print(f"""
  🐉 Uta v8 — Cursor-Competitive Web IDE

  🌐 Web GUI : http://localhost:3000
  📡 API     : http://localhost:8765

  Press Ctrl+C to stop both
        """)
        try:
            web_proc.wait()
        except KeyboardInterrupt:
            web_proc.kill()
            api_proc.kill()
    else:
        print(f"""
  🐉 Uta v8 API Server

  📡 http://localhost:8765
  📖 Endpoints: /api/health, /api/chat, /api/git/*, /api/ai/*, /api/files/*, /api/diff

  Press Ctrl+C to stop
        """)
        try:
            api_proc.wait()
        except KeyboardInterrupt:
            api_proc.kill()


def main():
    import argparse

    p = argparse.ArgumentParser(
        description="Uta v3 — AI Coding Agent Platform",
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
    p.add_argument("--provider", help="Override provider")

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

    # Web GUI / API
    p.add_argument("--web", action="store_true", help="Start API server + Web GUI (http://localhost:3000)")
    p.add_argument("--api", action="store_true", help="Start API server only (http://localhost:8765)")

    a = p.parse_args()

    if a.version:
        print("Uta v6 — AI Coding Agent Platform"); return

    cwd = Path(a.cwd).resolve() if a.cwd else Path.cwd()
    mode = a.mode or os.environ.get("UTA_MODE", "ask")
    if a.quiet or a.interactive:
        mode = "allow"

    # ── Daemon Commands ──

    if a.daemon:
        from daemon import start_daemon

        # Combo: daemon + telegram
        if a.telegram:
            import threading
            print("🚀 Starting Uta daemon + Telegram bot...")
            dt = threading.Thread(target=start_daemon, args=(cwd,), daemon=True)
            dt.start()
            import time; time.sleep(2)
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
            import time; time.sleep(1)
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
        print("🐉 Uta v6 — Terminal UI")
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
            import time; time.sleep(3)
        run(port=port)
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

    if a.interactive or (not a.task and sys.stdin.isatty()):
        from core import Agent
        ag = Agent(cwd=cwd, mode=mode, cfg=cfg)
        print(f"💻 Uta v7 — {cwd}  (model: {ag.model})")
        print("Type a task, or /help for commands. Ctrl+C or 'exit' to quit.")
        while True:
            try:
                t = input("\n🎯 > ").strip()
                if t.lower() in ("quit", "exit", "q"):
                    break
                if t.lower() in ("help", "/help"):
                    print(p.epilog)
                    continue
                if t:
                    result = ag.run(t)
                    print(f"\n✅ {result}")
            except KeyboardInterrupt:
                print("\n👋")
                break
    elif a.task:
        from core import Agent
        ag = Agent(cwd=cwd, mode=mode, cfg=cfg)
        task_str = " ".join(a.task)
        r = ag.run(task_str)
        print(f"\n✅ {r}" if not a.quiet else r)
    else:
        # Show friendly launch menu
        print(f"""
  🐉  Uta v8  —  AI Coding Environment

  ┌────────────────────────────────────────────┐
  │  1  🌐  Web GUI       (react + monaco)     │
  │  2  📡  API Server    (port 8765)          │
  │  3  🖥️  Terminal UI   (textual TUI)        │
  │  4  💬  Chat          (interactive)        │
  │  5  🚀  Task          (one-shot)           │
  │                                            │
  │  ?  ❓  Help          (all options)        │
  │  q  ❌  Quit                               │
  └────────────────────────────────────────────┘

  Usage:  uta <number>     or     uta --flag

  Examples:
    uta 1          Start the web IDE
    uta 2          Start API server
    uta --tui      Terminal-based IDE
    uta "fix bug"  Run an AI task
""")
        try:
            choice = input("  → ").strip().lower()
            if choice == "1" or choice == "web":
                a.web = True
                return _run_web_api(a, UTA_DIR, sys.executable)
            elif choice == "2" or choice == "api":
                a.api = True
                return _run_web_api(a, UTA_DIR, sys.executable)
            elif choice == "3" or choice == "tui":
                from tui import run_tui
                run_tui(str(cwd))
                return
            elif choice == "4" or choice == "chat":
                from core import Agent
                ag = Agent(cwd=cwd, mode="allow", cfg=cfg)
                print(f"💬 Uta interactive — {cwd}  (model: {ag.model})")
                while True:
                    t = input("🎯 > ").strip()
                    if t.lower() in ("quit", "exit", "q"):
                        break
                    if t:
                        print(f"\n✅ {ag.run(t)}\n")
                return
            elif choice == "5" or choice == "task":
                t = input("  Task: ").strip()
                if t:
                    from core import Agent
                    ag = Agent(cwd=cwd, cfg=cfg)
                    print(f"\n✅ {ag.run(t)}")
                return
            elif choice in ("?", "help"):
                p.print_help()
                return
            else:
                print("  👋 Bye!")
        except KeyboardInterrupt:
            print("\n  👋 Bye!")
        return


if __name__ == "__main__":
    main()
