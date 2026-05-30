# Uta Project Guide

A comprehensive guide to the Uta AI Coding Agent Platform.

---

## Overview

**Uta v3** is a self-hosted AI coding agent platform that operates in your terminal. It reads code, writes files, runs commands, connects to MCP servers, searches the web, and executes tasks autonomously. Think of it as an open-source, self-hosted alternative to Claude Code â no subscription, no vendor lock-in.

---

## Capabilities

- **Code Reading & Writing** â Read files with offset/limit, write files with secret scanning and auto-snapshots, edit via find-and-replace
- **File Search** â Glob patterns, ripgrep/grep search
- **Git Integration** â Status, diff, log, commit, push, and PR creation via `gh` CLI
- **Web Access** â DuckDuckGo search and URL content fetching
- **MCP Client** â Connect any MCP server (filesystem, database, browser, custom tools)
- **LSP Diagnostics** â Real-time code diagnostics (pyright, tsc)
- **Plan Mode** â `/plan "goal"` generates a structured plan, `/execute` steps through it
- **Hooks System** â Deterministic pre/post tool hooks (format, lint, test on every edit)
- **Persistent Memory** â Daily notes and long-term memory across sessions
- **Enhanced Diff** â `/diff`, `/diff file.py`, `/diff HEAD~1` with file history
- **File History** â Auto-snapshots before every file edit
- **Cron Scheduling** â In-process cron via `/schedule_add`
- **Config System** â `.utarc` per-project config + global `~/.uta/settings.json`
- **Smart Compaction** â Auto-compacts context at 60K/120K with summaries
- **Cost Tracking** â Tracks token usage and cost per model

---

## Security Rules (Never Violate)

1. **Never output, write, or commit** API keys, passwords, tokens, .env contents, SSH keys, or credentials
2. **Never hardcode secrets** in files â use environment variables or placeholders
3. **If you read a .env or credentials file**: do NOT echo the contents back
4. **If you discover a secret** in any file: REDACT IT in your output, show `[REDACTED]`
5. **Before writing any file**, check its content for leaked credentials
6. **Never push .env files or credential files** to git
7. **When done**, verify no secrets leaked in your output

---

## Tool Format

Uta exposes 20 tools that can be called by the AI agent:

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

Tools are called in the format:
```
TOOL: toolName("arg1", "arg2", ...)
TOOL: toolName()
```
Multiple tools can be called in one response, each on its own line. Tools execute in order and results return together.

---

## Special Commands

| Command | Description |
|---------|-------------|
| `/plan "<goal>"` | Generate a structured plan from a goal |
| `/execute` | Execute the next step of the current plan |
| `/plan_status` | Show the current plan and its status |
| `/plan_save <name>` | Save the current plan |
| `/plan_load <name>` | Load a saved plan |
| `/plan_list` | List all saved plans |
| `/diff [file|ref]` | Show enhanced diff |
| `/diff_history <file>` | Show file history |
| `/memory note: <text>` | Save a note to memory |
| `/memory today` | Show today's memory |
| `/memory recent` | Show recent memory |
| `/config <key> <value>` | Set a config value |
| `/tools` | List all available tools |
| `/cost` | Show session cost |

---

## Usage Examples

```bash
uta "Fix all bugs in main.py"           # Direct task
uta -i                                    # Interactive mode
uta "/plan 'refactor auth module'"       # Plan mode
uta "/diff"                               # See changes
uta "git_commit('fix bug')"               # Commit
uta "git_push_pr('Fix bug', 'desc')"      # Create PR
uta "mcp_add('fs', 'npx', '-y', '@modelcontextprotocol/server-filesystem', '.')"  # Add MCP server
uta "/memory note: fixed auth bug"        # Save memory
uta "lsp_diagnostics('app.py')"           # Code diagnostics
uta "/diff_history main.py"               # File history
```

---

## Architecture

Uta's startup sequence: config load â module imports â agent init â tool registry â git tools â file ops â LSP â diff â memory â hooks â planner â 3 live API calls (glob, git, read).

The core agent loop coordinates:
- LLM interaction (OpenAI-compatible API)
- Tool execution with hook pre/post
- Cost tracking
- Smart context compaction
- Memory, Plan, and Config integration

---

## Model Support & Cost Tracking

Supported models with per-token costs (per million tokens):

| Model | Input Cost | Output Cost |
|-------|-----------|-------------|
| deepseek-chat | $0.27 | $1.10 |
| deepseek/deepseek-chat | $0.27 | $1.10 |
| deepseek-v4-flash | $0.27 | $1.10 |
| gpt-4o | $2.50 | $10.00 |
| gpt-4o-mini | $0.15 | $0.60 |
| sonnet-4 | $3.00 | $15.00 |
| claude-sonnet-4 | $3.00 | $15.00 |
| default | $0.50 | $1.50 |

---

## License

MIT â do whatever you want with it.

---

*Auto-updated 2026-05-30 02:50*