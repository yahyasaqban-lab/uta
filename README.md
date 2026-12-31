<p align="center">
  <img alt="Uta — Hayula AI Lab" src="screenshots/social-preview.svg" width="100%">
</p>

<h1 align="center">Uta v7 — AI Coding Agent Platform</h1>

<p align="center">
  <strong>Matter takes form.</strong> · <strong>المادة تأخذ شكلها</strong> — <em>Sovereign, local-first AI</em>
</p>

<p align="center">
  <a href="https://github.com/yahyasaqban-lab/uta/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-FACC15.svg" alt="MIT License"></a>
  <a href="https://github.com/yahyasaqban-lab/uta/actions/workflows/ci.yml"><img src="https://github.com/yahyasaqban-lab/uta/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://hayula.xyz"><img src="https://img.shields.io/badge/Hayula_AI_Lab-hayula.xyz-F97316" alt="Hayula AI Lab"></a>
  <img src="https://img.shields.io/badge/python-3.9+-111827" alt="Python">
  <img src="https://img.shields.io/badge/rust-1.95+-EF4444" alt="Rust">
</p>

<p align="center">
  <img src="docs/brand/four-part-bar.svg" alt="" width="100%" height="6">
</p>

**Uta** is a self-hosted AI coding agent platform by **Hayula AI Lab** with **6 surfaces**: Terminal, Chat, TUI, Web GUI, CLI, and daemon. Give it a task — it reads your code, writes files, runs commands, connects to MCP servers, searches the web, and gets things done.

Runs locally on your own hardware and API keys with zero subscription and no vendor lock-in.

Built by [Hayula AI Lab](https://hayula.xyz) — sovereign, local-first, open-source AI.

---

## ⚡ Install

**Requirements:** Python 3.9+ only. **Git is NOT required** — the installer
downloads the source over HTTPS automatically if git isn't installed.
If Python is missing (or older than 3.9), the installer auto-installs
Python 3.13 via winget on Windows.

**CLI — one command**

```bash
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/yahyasaqban-lab/uta/main/install.sh | bash
```

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/yahyasaqban-lab/uta/main/install.ps1 | iex
```

Then open a new terminal and run `uta`.

**Desktop app** — download from the [latest release](https://github.com/yahyasaqban-lab/uta/releases/latest):

| Platform | File |
|----------|------|
| macOS (Intel + Apple Silicon) | `Uta_<version>_universal.dmg` |
| Windows | `Uta_<version>_x64-setup.exe` or `Uta_<version>_x64_en-US.msi` |
| Linux | `.AppImage`, `.deb` (Debian/Ubuntu) or `.rpm` (Fedora/RHEL) |
| VS Code | `uta-ai-hayula-<version>.vsix` |

Every file is listed in `SHA256SUMS.txt` on the release.

---

## 📝 Commands-as-Markdown (New in v7.1.0)

Write commands as plain `.md` files with YAML frontmatter. Drop a file in `~/.uta/commands/` — it auto-registers as `/command-name`.

```markdown
---
allowed-tools: Bash(git *), Read(*)
description: Commit, push, and open a PR
---
- Branch: !`git branch --show-current`
- Task: Commit all changes and push
```

**Features:** `allowed-tools` scoping, `!`shell injection``, `$ARGUMENTS` passthrough, auto-discovery.

---

## 🔌 Hook System (New in v7.1.0)

Hooks listen to lifecycle events. Place a `hooks/hooks.json` in your plugin dir:

```json
{
  "hooks": {
    "PostToolUse": [{
      "matcher": "Edit|Write",
      "hooks": [{"type": "command", "command": "python3 scanner.py", "timeout": 10}]
    }],
    "Stop": [{
      "hooks": [{"type": "prompt", "prompt": "Review your changes before exiting."}]
    }]
  }
}
```

**Events:** `SessionStart`, `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop`, `PreCompact`

**Types:** `command` (run script), `prompt` (inject LLM instruction), `mcp_tool` (call MCP)

---

## 📦 Plugin Manifest (New in v7.1.0)

Drop a `plugin.json` in any plugin directory:

```json
{
  "name": "my-plugin",
  "version": "1.0.0",
  "commands": "commands/",
  "hooks": "hooks/hooks.json",
  "skills": "skills/"
}
```

Uta auto-discovers it alongside native `.so`/`.dylib`/`.dll` plugins.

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

## 📦 VS Code Extension

Uta ships with a VS Code extension (`vscode-extension/uta-ai-hayula-7.1.0.vsix`) featuring WebSocket streaming (`ws://localhost:8765/ws/chat-enhanced`), live `/api/models` selection, tool call cards, inline approvals, and one-click **Apply to Editor**.

```bash
code --install-extension vscode-extension/uta-ai-hayula-7.1.0.vsix
```

---

## 📱 Mobile Apps

Uta runs on **Android** (APK) and **iOS** (coming soon) via [Tauri Mobile](https://tauri.app/start/mobile/) — same Rust backend, native platform rendering.

### 📦 Downloads

| Platform | Format | File |
|----------|--------|------|
| **Android** | `.apk` | Build from source — see below |
| **Linux** | `.deb` / `.rpm` / `.AppImage` | [Latest release](https://github.com/yahyasaqban-lab/uta/releases/latest) |
| **Windows** | `.exe` / `.msi` | [Latest release](https://github.com/yahyasaqban-lab/uta/releases/latest) |
| **macOS** | `.dmg` (universal) | [Latest release](https://github.com/yahyasaqban-lab/uta/releases/latest) |

```bash
# Install on Android (sideload)
# Build APK, transfer to phone, open the file

# Install on Debian/Ubuntu (after downloading from Releases)
sudo apt install ./Uta_*_amd64.deb

# Or one-command build + install
python3 setup.py install
```

### 🔧 Building for Android

```bash
# Prerequisites
export JAVA_HOME=/path/to/jdk17
export ANDROID_HOME=/path/to/android-sdk

# Build signed APK
npx tauri android build

# APK output:
# src-tauri/gen/android/app/build/outputs/apk/universal/release/
```

### 🔧 Building for iOS (macOS only)

```bash
# Requires Xcode + iOS SDK
npx tauri ios build
```

The desktop app includes:
- 🌐 **Full React IDE** with Monaco editor
- 🔌 **Native plugin system** (loads `.so`/`.dylib`/`.dll`)
- 🖥️ **Integrated terminal** (real PTY)
- 🔧 **File system access** with native dialogs
- ⚡ **Rust backend** — fast, memory-safe, low overhead

### 🔌 Native Plugin System

Write plugins in **Rust, C, C++, or any language that exports C ABI**:

```bash
# List loaded plugins
uta-plugin list

# Call a plugin tool
uta-plugin call hello greet '{"name":"Yahya"}'
# → "Hello, Yahya! 👋"
```

Plugins go in `~/.local/share/uta/plugins/` and expose tools via C ABI:
- `uta_plugin_info()` — metadata
- `uta_plugin_tools()` — tool definitions  
- `uta_plugin_init()` — initialization
- `uta_plugin_call()` — tool execution

### 🏗️ Building from Source

```bash
# Prerequisites
rustup install 1.95
npm install -g @tauri-apps/cli

# Build everything
python3 setup.py

# Or build specific targets
python3 setup.py deb    # .deb for Debian/Ubuntu
python3 setup.py rpm    # .rpm for Fedora/RHEL
python3 setup.py msi    # .msi for Windows (needs Windows)
python3 setup.py dmg    # .dmg for macOS (needs macOS)

# Development mode (hot reload)
python3 setup.py dev

# Clean
python3 setup.py clean
```

---

## ✨ Features

| | |
|---------|-------------|
| **🖥️ Terminal UI** | Cursor-style IDE with split panes, file tree, Monaco editor |
| **🌐 Web GUI** | React + Monaco editor with AI chat sidebar |
| **💬 Interactive Chat** | Persistent AI conversation with fixed logo header |
| **🖥️ Desktop App** | Native Tauri app — 5.4MB, no Electron bloat |
| **⚙️ CLI Mode** | One-shot tasks: `uta "fix bug in main.py"` |
| **🤖 Background Daemon** | Persistent agent running in the background |
| **📞 Telegram Bot** | Chat with Uta from your phone |
| **🗄  Task Queue** | Queue and manage multiple tasks |
| **🛠  Native Plugins** | Extend Uta with Rust/C plugins (.so/.dylib/.dll) |
|| **📝 Commands-as-MD** | Write commands as markdown files — no coding |
|| **🔌 Hook System** | Lifecycle hooks: PreToolUse, PostToolUse, Stop |
|| **📦 Plugin Manifest** | plugin.json auto-discovery system |
|| **🛡️ Security Hooks** | Pre-commit secret scanning via Orphanim |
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

### One-Line Install
```bash
curl -fsSL https://raw.githubusercontent.com/yahyasaqban-lab/uta/main/install.sh | bash
```

```bash
# Launch chatty interactive AI CLI (with ASCII welcome & live / commands)
uta

# Arrow-key onboarding wizard (provider, model, 0600 secrets.env, Telegram/Discord gateways)
uta setup

# Health & readiness report (local LLMs, cloud keys, daemon, gateways, MCP, Hayula)
uta doctor

# Run a one-shot task
uta "Fix all bugs in main.py"

# Short subcommands (no -- needed)
uta web         # Web IDE + 🌐 Gateway Hub (http://localhost:3000) + API (:8765)
uta api         # Unified API + OpenAI-compatible /v1 proxy (:8765)
uta tui         # Cursor-style Terminal UI
uta mcp         # Stdio MCP server for Claude / Cursor / Antigravity / Hayula
uta config      # View/manage ~/.uta/config.yaml & ~/.uta/SOUL.md
uta doctor      # Full system & LLM health check
uta integrate   # Connect Uta's 22 MCP tools directly into Hayula Agents
uta models      # List discovered local & cloud models
uta menu        # Classic arrow-key launcher menu
```

---

## 🧬 Config, `SOUL.md` & Gateway Hub

Uta uses a clean, human-readable configuration & identity layout (compatible with **Hayula Agents**):

- **`~/.uta/config.yaml`** — human-readable YAML config (`model`, `safety`, `gateways`, `mcp.servers`). Never stores raw secrets.
- **`~/.uta/secrets.env` (`0600`)** — private API keys & bot tokens (`TELEGRAM_BOT_TOKEN`, `DISCORD_BOT_TOKEN`, cloud keys), with automatic fallback to `~/hayula-agents/secrets.env` and `~/.hermes/config.yaml`.
- **`~/.uta/SOUL.md` & project `AGENTS.md` / `UTA.md` / `CLAUDE.md`** — markdown persona & workspace rules automatically injected into the agent's system prompt.
- **`uta config` & `uta doctor`** — inspect or update settings from the CLI:
  ```bash
  uta config                       # print ~/.uta/config.yaml
  uta config set model.provider ollama
  uta config set DEEPSEEK_API_KEY sk-...   # stored in ~/.uta/secrets.env (0600)
  uta config soul                  # view ~/.uta/SOUL.md (or `uta config soul edit`)
  uta doctor                       # live health report across LLMs, keys, bots & MCP
  ```
- **🌐 Gateway Hub in `uta web`** — click the **🌐** icon in the Web IDE activity bar to toggle **Telegram/Discord gateways**, add/remove **MCP servers**, link **Hayula Agents** in one click, edit **`SOUL.md`** & **`config.yaml`** live, and view the **Doctor** dashboard.

---

## 🐉 Hayula Agents Integration

Uta and **[Hayula Agents](https://github.com/yahyasaqban-lab/hayula-agents)** work standalone or together out of the box:

1. **One-command MCP bridge (`uta integrate` or `/integrate`)** — registers Uta's **22 coding tools** (`read`, `write`, `edit`, `bash`, `grep`, `glob`, `git_*`, `lsp_diagnostics`, `file_diff`, …) into `~/hayula-agents/config.yaml`.
2. **Use Uta as Hayula's provider** — start `uta api` (or `uta web`) and run:
   ```bash
   hayula --provider uta "Refactor the project and run tests"
   ```
   Or pick **Uta local agent (`:8765/v1`)** in `hayula setup` / `hayula dashboard`.
3. **Delegate from Uta to Hayula (`hayula_run` tool & `/hayula <task>`)** — Uta can dispatch bilingual research, browser, or parallel `--plan` sub-agent workflows to Hayula Agents directly from chat.
4. **Shared API keys** — Uta automatically falls back to `~/hayula-agents/secrets.env` (or `$HAYULA_HOME/secrets.env`) so you never configure keys twice.

---

## Interactive CLI (No Args)

Run `uta` with no arguments to open the conversational AI CLI. The header stays pinned at the top, the input box and status line stay pinned at the bottom, and the conversation scrolls in between:

```
  ██╗   ██╗████████╗ █████╗
  ██║   ██║╚══██╔══╝██╔══██╗
  ██║   ██║   ██║   ███████║
  ██║   ██║   ██║   ██╔══██║
  ╚██████╔╝   ██║   ██║  ██║
   ╚═════╝    ╚═╝   ╚═╝  ╚═╝
  Hey! I'm Uta (ollama/qwen3:32b) — project
  Ask me anything, or tell me what to build. Type / for commands.
──────────────────────────────────────────────────────────────────

❯ hi
Hello! What are we building today?

  ▶ /models      List available local & cloud models
    /model       Switch active model
╭────────────────────────────────────────────────────────────────╮
│ ❯ /mo                                                          │
╰────────────────────────────────────────────────────────────────╯
  ollama/qwen3:32b · ~/project · / commands · ↑↓ history · ctrl+c quit
```

Keys: `/` opens the command menu (`↑↓`, `Tab`, `Enter`), `↑↓` recalls history, `←→` / `Ctrl+A` / `Ctrl+E` move the cursor, `Ctrl+U` clears the line, `Ctrl+C` clears the line or quits. `PgUp` / `PgDn` (or `Shift+↑↓`) scroll back through the conversation; `Esc`, `End` or typing jumps back to the latest output. On a MacBook keyboard PgUp is `Fn+↑`. Set `UTA_CLASSIC=1` for the old line-by-line prompt.

While Uta works you can keep typing: your text stays in the input box (it never mixes into the output), and `Enter` queues it to run next. `Ctrl+C` stops the current task without quitting.

Approvals take one key: `y`/`Enter` yes once, `A` always for that command, `!` auto-approve everything for the rest of the session, `n` no, `N` never for that command. `/auto on|off` switches auto-approve any time; the status line shows `⚡ auto-approve` while it is on.

After each reply a line shows the time, tokens in/out, speed and how full the model's context is, e.g. `⏱ 7.4s · ↑ 1.5k in · ↓ 66 out · 16 tok/s · context 800 / 8.0k (10%)`. It turns yellow near the limit and red with a "Tokens exceeded" warning past it. The window size is read from Ollama and LM Studio; set `context_window` in config to override. `/tokens` shows the session totals.

### Picking a model

Press **`Ctrl+P`** (or type `/model`) to open the model picker above the input box. It lists every model Uta can reach right now, with where it runs, and marks the ones already **loaded** in memory and the one you're using:

```
  ▶ llama3.2:3b                         Ollama · localhost:11434        ● loaded ✓ current
    gemma4:12b                          Ollama · localhost:11434
    mlx-community/Qwen3-8B-4bit         oMLX · localhost:8000
    qwen3:32b                           Ollama @ studio · 192.168.1.20:11434   ● loaded
    + Add a server on another device…
    ⌕ Scan my network for model servers
╭──────────────────────────────────────────────────────────────╮
│ model ❯ qwen                                                 │
╰──────────────────────────────────────────────────────────────╯
```

Type to filter, `↑↓` to move, `Enter` to switch, `Esc` to cancel. `/model qwen` switches straight away when only one model matches, and otherwise opens the picker filtered. Your choice is saved for next time.

**Local servers are found automatically**, on whatever port they use: Ollama, LM Studio, oMLX, MLX (`mlx_lm.server`), llama.cpp, vLLM, Jan, KoboldCpp, LocalAI and text-generation-webui. Ollama and LM Studio also report which models are loaded.

**Servers on other devices** (a Mac Studio, a GPU box, …):

```bash
/endpoint add 192.168.1.20:11434          # or a full URL; Uta checks it and lists its models
/endpoint add https://llm.home.lan/v1 box # optional name
/endpoint scan                            # find servers on your local network
/endpoint list                            # saved servers and whether they're online
/endpoint remove box
```

The server must accept network connections: for Ollama set `OLLAMA_HOST=0.0.0.0`, in LM Studio enable *Serve on Local Network*, and start mlx_lm / oMLX / llama.cpp with `--host 0.0.0.0`. If it asks for an API key, Uta prompts for it and stores it in `~/.uta/secrets.env` (mode 0600).

---

## Full CLI Usage

```bash
uta                        Interactive conversational AI CLI
uta <task>                 Run a one-shot task
uta setup                  Arrow-key onboarding wizard (provider, model, keys, gateways)
uta doctor                 Health & readiness check across LLMs, keys, bots & MCP
uta config [get|set|soul]  Manage ~/.uta/config.yaml, secrets.env & SOUL.md
uta models                 List discovered local & cloud models
uta web                    Start Web GUI (with 🌐 Gateway Hub) + API server
uta api                    Start API server + /v1 OpenAI proxy (:8765)
uta tui                    Terminal UI (Cursor-style IDE)
uta mcp                    Run as stdio MCP server (22 tools)
uta integrate              Register Uta MCP tools in ~/hayula-agents/config.yaml
uta menu                   Open arrow-key launcher menu
uta daemon                 Start background daemon
uta chat                   Interactive chat with daemon
uta --model <model>        Override AI model
uta --provider <prov>      Override AI provider
uta --api-key <key>        Pass API key inline
uta --base-url <url>       Pass custom OpenAI-compatible base URL
uta -C /path               Set working directory
uta --diff <a> <b>         Side-by-side file diff
uta --status / --stop      Daemon status / stop
```

---

## Architecture

```
uta/
├── uta                  ← CLI entry point (symlink → /usr/local/bin/uta)
├── setup.py             ← Cross-platform build & install system
├── src-tauri/           ← Tauri desktop app (Rust + React):
│   ├── tauri.conf.json  ← App config, window, bundle targets
│   ├── src/main.rs      ← Entry point
│   ├── src/lib.rs       ← Plugin host integration + Tauri commands
│   ├── src/plugin_host.rs ← Native + manifest plugin loader
│   ├── src/hooks.rs     ← Hook system (lifecycle events)
│   ├── src/command_loader.rs ← Commands-as-Markdown parser
│   ├── src/commands.rs  ← Tauri IPC commands
│   ├── capabilities/    ← Permissions (fs, shell, dialog)
│   └── icons/           ← App icons (.png, .ico, .icns)
├── plugins/             ← Native plugin system (Rust/C):
│   ├── uta-plugin-host/ ← Rust plugin loader CLI
│   ├── uta-plugin-sdk/  ← C ABI header (uta_plugin.h)
│   ├── bridge.py        ← Python bridge to plugins
│   ├── examples/        ← Hello plugin, file-watch plugin
│   └── Makefile         ← Build + install
├── uta.desktop          ← Linux .desktop entry
├── uta.metainfo.xml     ← AppStream metadata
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

## Models & Providers

Pick any local or cloud provider in **`uta setup`**, in the Web IDE **⚙️ API & Model Settings**, or via `--provider`:

| Provider | Env Var / Endpoint | Default Model |
|----------|--------------------|---------------|
| **Ollama (Local)** | `localhost:11434/v1` | Auto-detected (e.g. `qwen3:32b`) |
| **LM Studio (Local)** | `localhost:1234/v1` | Loaded local model |
| **vLLM / llama.cpp** | `:8000/v1` · `:8080/v1` | Loaded local model |
| **Hayula Gateway** | `localhost:3456/v1` | `BinSaqban/Averroes-Q-Instruct` |
| **Claude (Anthropic)** | `ANTHROPIC_API_KEY` | `claude-sonnet-4-20250514` |
| **Gemini (Google)** | `GEMINI_API_KEY` | `gemini-2.5-flash` |
| **OpenAI** | `OPENAI_API_KEY` | `gpt-4o` |
| **DeepSeek** | `DEEPSEEK_API_KEY` | `deepseek-chat` |
| **Mistral** | `MISTRAL_API_KEY` | `mistral-large-latest` |
| **Groq** | `GROQ_API_KEY` | `llama-3.3-70b-versatile` |
| **OpenRouter** | `OPENROUTER_API_KEY` | `anthropic/claude-sonnet-4` |
| **xAI (Grok)** | `XAI_API_KEY` | `grok-3` |
| **Together / Fireworks / Qwen** | `TOGETHER_API_KEY` / `FIREWORKS_API_KEY` / `DASHSCOPE_API_KEY` | Provider defaults |

You can also point any OpenAI-compatible client at Uta's own proxy (`http://localhost:8765/v1`) to give any external app a local LLM with Uta's 21 tools.

---

## Testing

```bash
python3 test_uta.py
```

Runs: config load → module imports → agent init → tool registry → git tools → file ops → LSP → diff → memory → hooks → planner → live API calls.

---

## License

MIT — do whatever you want with it.
