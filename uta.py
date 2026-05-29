#!/usr/bin/env python3
"""
Uta v3 — Terminal AI coding agent

Features:
  - Agent loop with 20+ tools
  - MCP server integration
  - Hooks system (pre/post tool events)
  - Plan mode (/plan + /execute)
  - Persistent memory (/memory)
  - Enhanced diff viewer (/diff)
  - File history snapshots
  - Cron scheduling (/schedule)
  - LSP diagnostics
  - Per-project config (.utarc)
  - Git commit & PR creation
  - Cost tracking & token counting
  - Smart context compaction
  - Security guardrails (write/read/bash gates)

Usage:
  export DEEPSEEK_API_KEY=sk-xxx
  uta "Fix bugs in main.py"
  uta -i                         # Interactive mode
  uta /plan "refactor auth"      # Plan mode
  uta /diff                      # Diff viewer
  uta /plan "/execute"           # Execute plan step

Config:
  ~/.uta/settings.json           # Global config
  .utarc                         # Per-project config
  .uta/hooks.json                # Pre/post tool hooks
  .uta/memory/                   # Daily memory files
  .uta/plans/                    # Saved plans
  .uta/file_history/             # File snapshots
  .uta/schedule.json             # Cron jobs
"""

import os, sys
from pathlib import Path

# Add uta directory to path so imports work
UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from config import Config
from core import Agent, Permission


def main():
    import argparse

    p = argparse.ArgumentParser(
        description="Uta v3 — Terminal AI coding agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Special commands (interactive or as task):
  /plan "<goal>"        — Generate a structured plan
  /execute              — Execute the next plan step
  /plan_status          — Show plan status
  /plan_save <name>     — Save the plan
  /plan_load <name>     — Load a saved plan
  /plan_list            — List saved plans
  /diff [file|ref]      — Show enhanced diff
  /diff_history <file>  — Show file history
  /memory note: <text>  — Save a memory note
  /memory today         — Read today's notes
  /memory recent        — Read recent notes (7 days)
  /config <key> <value> — Set config value
  /tools                — List all tools
  /cost                 — Show session cost
  /mcp_list             — List MCP servers
  /mcp_add <name> <cmd> — Add MCP server
        """
    )
    p.add_argument("task", nargs="*", help="Task or command")
    p.add_argument("--cwd", "-C", help="Working directory")
    p.add_argument("--mode", "-m", choices=["ask", "allow", "deny"], help="Permission mode")
    p.add_argument("--interactive", "-i", action="store_true", help="Interactive mode")
    p.add_argument("--quiet", "-q", action="store_true", help="Quiet mode (minimal output)")
    p.add_argument("--version", "-V", action="store_true", help="Show version")
    p.add_argument("--model", help="Override model (e.g., 'gpt-4o', 'claude-sonnet-4')")
    p.add_argument("--provider", help="Override provider (e.g., 'openai', 'deepseek', 'openrouter')")
    a = p.parse_args()

    if a.version:
        print("Uta v3.0 — Agent Platform"); return

    cwd = Path(a.cwd).resolve() if a.cwd else Path.cwd()
    mode = a.mode or os.environ.get("UTA_MODE", "ask")

    if a.quiet or a.interactive:
        mode = "allow"

    # Load config and apply CLI overrides
    cfg = Config(cwd)
    if a.model:
        cfg.set("model", a.model)
    if a.provider:
        cfg.set("provider", a.provider)

    ag = Agent(cwd=cwd, mode=mode, cfg=cfg)

    if a.interactive:
        print(f"💻 Uta v3 — {cwd}  (model: {ag.model})")
        print("Type your task, or /help for commands. Ctrl+C or 'exit' to quit.")
        while True:
            try:
                t = input("\n🎯 > ").strip()
                if t.lower() in ("quit", "exit", "q"): break
                if t.lower() in ("help", "/help"):
                    print(p.epilog); continue
                if t:
                    result = ag.run(t)
                    print(f"\n✅ {result}")
            except KeyboardInterrupt:
                print("\n👋"); break
    elif a.task:
        task_str = " ".join(a.task)
        r = ag.run(task_str)
        print(f"\n✅ {r}" if not a.quiet else r)
    else:
        # No task: enter interactive if stdin is a tty, else show help
        if sys.stdin.isatty():
            print(f"💻 Uta v3 — {cwd}  (model: {ag.model})")
            print("Interactive mode. Ctrl+C or 'exit' to quit.")
            while True:
                try:
                    t = input("\n🎯 > ").strip()
                    if t.lower() in ("quit", "exit", "q"): break
                    if t:
                        result = ag.run(t)
                        print(f"\n✅ {result}")
                except KeyboardInterrupt:
                    print("\n👋"); break
        else:
            p.print_help()


if __name__ == "__main__":
    main()
