
      ██╗   ██╗████████╗ █████╗ 
      ██║   ██║╚══██╔══╝██╔══██╗
      ██║   ██║   ██║   ███████║
      ██║   ██║   ██║   ██╔══██║
      ╚██████╔╝   ██║   ██║  ██║
       ╚═════╝    ╚═╝   ╚═╝  ╚═╝

    **Uta v3 — AI Coding Agent Platform** 🐉

---

**Uta** is a self-hosted AI coding agent platform that works in your terminal. Give it a task — it reads your code, writes files, runs commands, connects to MCP servers, searches the web, and gets things done.

Like Claude Code, but: **zero subscription, no vendor lock-in, runs on your own API keys or local models + MCP extensibility.**

---

## ✨ What's New in v3

| Feature | Description |
|---------|-------------|
| **MCP Client** | Connect any MCP server (filesystem, database, browser, custom) |
| **Git Commit + PR** | Stage, commit, push, and open PRs via `gh` CLI |
| **Plan Mode** | `/plan "goal"` → structured plan → `/execute` step by step |
| **LSP Diagnostics** | Real-time code diagnostics (pyright, tsc) |
| **Hooks System** | Deterministic pre/post tool hooks (format, lint, test on every edit) |
| **Persistent Memory** | Daily notes + long-term memory across sessions |
| **Enhanced Diff** | `/diff`, `/diff file.py`, `/diff HEAD~1` with file history |
| **File History** | Auto-snapshots before every file edit |
| **Cron Scheduling** | In-process cron via `/schedule_add` |
| **Config System** | `.utarc` per-project + global `~/.uta/settings.json` |
| **Smart Compaction** | Auto-compacts context at 60K/120K with summaries |
| **Security Guardrails** | Write gate, read gate, bash gate, secret redaction |

---

## Quick Start

```bash
# Clone the repo
git clone https://github.com/yahyasaqban-lab/uta.git
cd uta

# Set your API key
export DEEPSEEK_API_KEY="sk-..."

# Install as command
chmod +x uta.py && sudo ln -sf "$PWD/uta.py" /usr/local/bin/uta

# Run it
uta "Fix all bugs in main.py"
```

Or if you already have the symlink:
```bash
uta -i                                    # Interactive mode
uta "/plan 'refactor auth module'"        # Plan mode
uta "/diff"                               # See changes
uta "git_commit('fix bug')"               # Commit
uta "git_push_pr('Fix bug', 'desc')"      # Create PR
uta "mcp_add('fs', 'npx', '-y', '@modelcontextprotocol/server-filesystem', '.')"  # Add MCP server
uta "/memory note: fixed auth bug"        # Save memory
uta "lsp_diagnostics('app.py')"           # Code diagnostics
uta "/diff_history main.py"               # File history
```

---

## 20 Tools

| Tool | Description |
|------|-------------|
| `read` | Read file with offset/limit |
| `write` | Write file (secret scan + auto-snapshot) |
| `edit` | Find-and-replace with diff |
| `grep` | Search files (ripgrep/grep) |
| `glob` | Find files by glob pattern |
| `git_status` | Working tree status |
| `git_diff` | Uncommitted diff |
| `git_log` | Recent commits |
| `git_commit` | Stage + commit |
| `git_push_pr` | Push branch + create PR |
| `web_search` | DuckDuckGo search |
| `web_fetch` | Fetch URL content |
| `mcp_list` | List MCP servers |
| `mcp_add` | Add MCP server |
| `mcp_remove` | Remove MCP server |
| `mcp_call` | Call MCP tool |
| `lsp_diagnostics` | LSP code diagnostics |
| `schedule_add` | Add cron job |
| `schedule_list` | List cron jobs |
| `schedule_remove` | Remove cron job |

---

## Architecture

```
uta/
├── uta.py          ← CLI entry point
├── core.py         ← Agent loop, permissions, cost tracking
├── config.py       ← .utarc + settings.json
├── hooks.py        ← Pre/post tool hooks system
├── memory.py       ← Persistent session memory
├── plan.py         ← Plan mode (/plan + /execute)
├── diff_viewer.py  ← Enhanced diff viewer
├── tools/
│   ├── __init__.py ← Tool registry
│   ├── files.py    ← read/write/edit/grep/glob + history
│   ├── git.py      ← status/diff/log/commit/push_pr
│   ├── web.py      ← search + fetch
│   ├── mcp.py      ← MCP client
│   ├── lsp.py      ← LSP diagnostics
│   └── schedule.py ← Cron scheduling
├── .utarc          ← Per-project config
├── test_uta.py     ← Smoke test suite
└── get_key.py      ← Hermes config key helper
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

| Backend | Env Var | Model |
|---------|---------|-------|
| **DeepSeek** | `DEEPSEA_API_KEY` | `deepseek-chat` (default) |
| **OpenRouter** | `OPENROUTER_API_KEY` | Any model via OpenRouter |
| **OpenAI** | `OPENAI_API_KEY` | `gpt-4o`, `gpt-4o-mini` |
| **Anthropic** | `ANTHROPIC_API_KEY` | `claude-sonnet-4` |
| **Local Ollama** | (none, auto-detect) | `llama3` fallback |

Override per session: `uta --model gpt-4o --provider openai "task"`

---

## Config

**Global:** `~/.uta/settings.json`
**Per-project:** `.utarc` in project root

```json
{
  "settings": {
    "model": "deepseek-v4-flash",
    "provider": "deepseek",
    "file_history": true,
    "compact_threshold": 60000
  }
}
```

Set from CLI: `uta "/config model gpt-4o"`

---

## Hooks (Deterministic Tool Events)

Create `.uta/hooks.json` in your project:

```json
{
  "pre": { "write": ["black --check {path}"], "edit": [] },
  "post": { "write": ["black {path}"], "*": ["git status --short"] }
}
```

Runs BEFORE/AFTER every matching tool call. Agent CANNOT bypass them.

---

## Why Uta?

- **$0.0005 per task** with DeepSeek (vs $0.03+ with Claude API)
- **$0 forever** with local Ollama models
- **No subscription** — no $20/month for Claude Pro or Cursor
- **No vendor lock-in** — switch models anytime
- **MCP extensible** — connect any MCP server for new capabilities
- **Hard security** — gates can't be talked around by the LLM
- **Modular** — easy to extend or convert to a persistent agent

---

## Testing

```bash
python3 test_uta.py
```

Runs: config load → module imports → agent init → tool registry → git tools → file ops → LSP → diff → memory → hooks → planner → 3 live API calls (glob, git, read).

---

## License

MIT — do whatever you want with it.
