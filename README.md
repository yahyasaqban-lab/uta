
    ██╗   ██╗████████╗ █████╗ 
    ██║   ██║╚══██╔══╝██╔══██╗
    ██║   ██║   ██║   ███████║
    ██║   ██║   ██║   ██╔══██║
    ╚██████╔╝   ██║   ██║  ██║
     ╚═════╝    ╚═╝   ╚═╝  ╚═╝

  **Uta v7 — AI Coding Agent Platform** 🐉

---

**Uta** is a self-hosted AI coding agent platform with **6 surfaces**: Terminal, Chat, TUI, Web GUI, CLI, and daemon. Give it a task — it reads your code, writes files, runs commands, connects to MCP servers, searches the web, and gets things done.

Like Claude Code × Cursor, but: **zero subscription, no vendor lock-in, runs on your own API keys, with multiple interfaces.**

---

## 📸 Screenshots

| Menu (arrow-key navigable) | Interactive Chat (persistent header) |
|:---:|:---:|
| ![Menu](screenshots/menu.svg) | ![Chat](screenshots/chat.svg) |

| Terminal UI (Cursor-style IDE) |
|:---:|
| ![TUI](screenshots/tui.svg) |

---

## 🔌 Chrome Extension

Uta comes with a Chrome side panel extension that gives you AI-powered code analysis on any developer site.

**Features:**
- 🤖 AI chat side panel on GitHub, Stack Overflow, CodePen, Replit
- 🧠 Analyze code in any PR, issue, or discussion
- 💾 Persistent conversation history
- 🎯 Context-aware suggestions

**Install:**
1. Open `chrome://extensions`
2. Enable **Developer mode**
3. Click **Load unpacked** → select `uta/extension/`
4. Pin the extension and click the icon to open the side panel

Or load it directly: `extension/` directory in this repo.

---

## 📦 VS Code Extension (Coming Soon)

A VS Code extension is in the works — stay tuned! Contributions welcome.

---

## ✨ Features

| | |
|---------|-------------|
| **🖥️ Terminal UI** | Cursor-style IDE with split panes, file tree, Monaco editor |
| **🌐 Web GUI** | React + Monaco editor with AI chat sidebar |
| **💬 Interactive Chat** | Persistent AI conversation with fixed logo header |
| **⚙️ CLI Mode** | One-shot tasks: `uta "fix bug in main.py"` |
| **🤖 Background Daemon** | Persistent agent running in the background |
| **📞 Telegram Bot** | Chat with Uta from your phone |
| **🗄  Task Queue** | Queue and manage multiple tasks |
| **🛠  Native Plugins** | Extend Uta with Rust/C plugins (.so/.dylib/.dll) |
| **🌐 Chrome Extension** | AI side panel for GitHub, Stack Overflow, etc. |
| **MCP Client** | Connect any MCP server (filesystem, database, browser) |
| **Git Integration** | Stage, commit, push, PRs, diff viewer |
| **Plan Mode** | `/plan` → structured plan → `/execute` step by step |
| **LSP Diagnostics** | Real-time code diagnostics (pyright, tsc) |
| **File History** | Auto-snapshots before every file edit |
| **Cron Scheduling** | In-process cron for recurring tasks |
| **Persistent Memory** | Cross-session memory with daily notes |
| **Web Search** | DuckDuckGo + URL fetching built-in |
| **Smart Compaction** | Auto-compacts context at 60K/120K with summaries |
| **Security Guardrails** | Permission modes: ask / allow / deny |

---

## Quick Start

```bash
# Run anything — no install needed if `uta` is in PATH
uta "Fix all bugs in main.py"

# Interactive chat
uta -i

# Cursor-style TUI
uta --tui

# Web GUI (http://localhost:3000)
uta --web

# API server only (http://localhost:8765)
uta --api

# Background daemon
uta --daemon

# Telegram bot
uta --telegram
```

---

## Menu (No Args)

Just run `uta` with no arguments to get an interactive menu:

```
  _______  _______  _______
 |   |   ||_     _||   _   |
 |   |   |  |   |  |       |
 |_______|  |___|  |___|___|

  v7 — AI Coding Environment
  Working in: /home/you/project

  ▶ 💬  Chat             Interactive AI chat session
    🖥️  Terminal UI     Textual-based TUI IDE
    🌐  Web GUI          Web IDE (Cursor-competitive)
    📡  API Server       API server on port 8765
    ⚙️  CLI              Run a direct command
    🤖  Daemon           Start/Stop background daemon
    🚀  Task             Run a one-shot AI task
    📋  Queue            View task queue
    📞  Telegram         Start Telegram bot
    ❓  Help             Show all CLI options

  ↑↓ navigate  ↵ select  q quit
```

---

## Full CLI Usage

```bash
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
uta --status             Daemon status
uta --stop               Stop daemon
uta --gemini-ping        Test Gemini API connection
uta --gemini-free <txt>  Route through Gemini free tier
uta --magic-doc-scan     Scan for MAGIC DOC files
```

---

## Architecture

```
uta/
├── uta                  ← CLI entry point (symlink → /usr/local/bin/uta)
├── core.py              ← Agent loop, permissions, cost tracking
├── config.py            ← Config (.utarc + settings.json)
├── daemon.py            ← Background daemon
├── chat.py              ← Terminal & Telegram chat adapters
├── task_queue.py        ← Task queue
├── tui/                 ← Terminal UI (Textual framework)
│   ├── __init__.py      ← Main TUI app (activity bar, sidebar, editor)
│   ├── theme.py         ← Catppuccin × Cursor dark theme
│   ├── editor_pane.py   ← Code editor pane
│   ├── chat_pane.py     ← AI chat pane
│   ├── file_tree.py     ← File explorer sidebar
│   └── ...
├── server/              ← FastAPI backend
│   ├── api.py           ← REST endpoints (chat, files, git, AI, terminal)
│   └── launch.py        ← Server launcher
├── web/                 ← React web GUI (Monaco editor)
│   ├── src/
│   └── public/
├── extension/           ← Chrome extension (side panel)
│   ├── manifest.json
│   ├── background.js
│   ├── content.js
│   ├── panel.html
│   └── icons/
├── screenshots/         ← README screenshots
├── tools/
│   ├── files.py         ← read/write/edit/grep/glob + history
│   ├── git.py           ← status/diff/log/commit/push_pr
│   ├── web.py           ← search + fetch
│   ├── mcp.py           ← MCP client
│   ├── lsp.py           ← LSP diagnostics
│   ├── code_review.py   ← PR review
│   └── diff_view.py     ← Side-by-side diff
├── services/
│   ├── gemini.py        ← Gemini free tier router
│   └── ...
├── memory.py            ← Persistent session memory
├── plan.py              ← Plan mode (/plan + /execute)
├── orchestrator.py      ← Multi-agent orchestration
├── watcher.py           ← File watcher
├── diff_viewer.py       ← Enhanced diff viewer
└── test_uta.py          ← Smoke test suite
```

---

## Permission Modes

```bash
uta "run script"                         # Ask before each command (default)
export UTA_MODE=allow; uta "deploy..."   # Auto-approve all commands
export UTA_MODE=deny;  uta "read files"  # Block all commands, read-only
uta -i                                   # Interactive (auto-allow)
```

---

## Models

Any provider with an API key works:

| Provider   | Env Var               | Example Model               |
|------------|-----------------------|-----------------------------|
| **DeepSeek**  | `DEEPSEEK_API_KEY`  | `deepseek-chat`             |
| **OpenRouter**| `OPENROUTER_API_KEY`| Any model via OpenRouter    |
| **OpenAI**    | `OPENAI_API_KEY`    | `gpt-4o`, `gpt-4o-mini`    |
| **Anthropic** | `ANTHROPIC_API_KEY` | `claude-sonnet-4`           |
| **Gemini**    | `GEMINI_API_KEY`    | `gemini-2.0-flash` (free!)  |
| **Groq**      | `GROQ_API_KEY`      | `llama-3.3-70b` (fast!)     |
| **Local**     | (none)              | Ollama, llama.cpp           |

Override per session: `uta --model gpt-4o --provider openai "task"`

---

## Why Uta?

- **$0.0001 per task** with DeepSeek (vs $0.03+ with Claude API)
- **$0 forever** with Gemini free tier (2M tokens/day!)
- **No subscription** — no $20/month for Claude Pro or Cursor
- **No vendor lock-in** — switch models anytime
- **6 interfaces** — TUI, Web, CLI, Chat, Daemon, Telegram
- **MCP extensible** — connect any MCP server for new capabilities
- **Hard security** — gates can't be talked around by the LLM
- **Modular** — easy to extend or convert to a persistent agent

---

## Testing

```bash
python3 test_uta.py
```

Runs: config load → module imports → agent init → tool registry → git tools → file ops → LSP → diff → memory → hooks → planner → live API calls.

---

## License

MIT — do whatever you want with it.
