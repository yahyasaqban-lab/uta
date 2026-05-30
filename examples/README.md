# Uta Plugins, Commands & Hooks Examples

This directory contains example plugins, commands-as-markdown, and hooks demonstrating Uta's extensibility system — inspired by Claude Code's architecture.

## 📂 Structure

```
examples/
├── commands/           # Commands-as-Markdown
│   ├── commit-push-pr.md   # Git workflow
│   ├── run-tests.md        # Test runner
│   └── security-audit.md   # Security review
├── hooks/              # Hook system
│   ├── hooks.json          # Hook manifest
│   └── scripts/            # Hook handler scripts
│       ├── scan_secrets.py     # Pre-commit secret scanner
│       └── session_summary.py  # End-of-session review
└── plugins/            # Plugin manifests (create yours here!)
```

## 🎯 Commands-as-Markdown

Commands are plain `.md` files with YAML frontmatter. Drop a file in `~/.uta/commands/` and use it with `/command-name`.

```markdown
---
allowed-tools: Bash(git *), Read(*)
description: What this command does
argument-hint: "USAGE [--flags]"
---
## Context
- Current branch: !`git branch --show-current`

## Task
Do the thing...
```

**Features:**
- `allowed-tools` — restricts what the command can do
- `!`command`` — shell injection (runs at load time)
- `$ARGUMENTS` — passes user arguments

## 🔌 Hook System

Hooks listen to lifecycle events. Place a `hooks.json` in your plugin directory:

```json
{
  "description": "My Plugin Hooks",
  "hooks": {
    "PostToolUse": [{
      "matcher": "Edit|Write",
      "hooks": [{
        "type": "command",
        "command": "python3 /path/to/checker.py",
        "timeout": 10
      }]
    }],
    "SessionStart": [{
      "hooks": [{
        "type": "prompt",
        "prompt": "Remember to check for X..."
      }]
    }]
  }
}
```

**Available Events:** SessionStart, PreToolUse, PostToolUse, UserPromptSubmit, Stop, PreCompact

**Hook Types:** `command` (run script), `prompt` (inject LLM instruction), `mcp_tool` (call MCP server)

## 📦 Plugin Manifest (plugin.json)

Drop this in any plugin directory and Uta auto-discovers it:

```json
{
  "name": "my-plugin",
  "version": "1.0.0",
  "description": "Does something useful",
  "author": { "name": "You", "email": "you@example.com" },
  "commands": "commands/",
  "hooks": "hooks/hooks.json",
  "skills": "skills/"
}
```

**Supported paths:** `commands/`, `hooks/`, `agents/`, `skills/` — all relative to the plugin root.

## 🚀 Getting Started

1. Copy any command to `~/.uta/commands/` and reload
2. Copy any hook to `~/.uta/hooks/` with a `hooks.json`
3. Create a plugin dir with `plugin.json` in `~/.uta/plugins/`

No compilation needed. Just markdown and JSON.
