# Uta v6: Cursor + Antigravity Fusion Plan

## Goal
Turn Uta into an AI-native coding environment like Cursor, with deep Google Gemini/Vertex integration like Antigravity.

## Phases

### Phase 1: TUI Editor Mode (`uta --tui`)
Like Cursor's terminal UI / Hermes Agent's Ink UI

- [ ] **Ink-based React TUI** — Terminal UI framework (react + ink)
- [ ] **Split-pane layout** — Chat | Editor | Diagnostics
- [ ] **Chat pane** — Agent conversation with markdown rendering
- [ ] **Editor pane** — File viewer/editor with syntax highlighting
- [ ] **Diagnostics pane** — LSP errors/warnings in real-time
- [ ] **Vim mode** — Modal editing (insert/normal/visual)
- [ ] **Command palette** — `/` commands
- [ ] **Status bar** — Model, tokens, cost, mode indicator

### Phase 2: Inline Code Editing (Cursor-style)
- [ ] **Diff viewer** — Side-by-side diff before applying changes
- [ ] **Multi-file edit** — Apply edits across multiple files at once
- [ ] **Context-aware code** — LSP hover, go-to-definition, completions
- [ ] **Quick fixes** — Auto-fix LSP diagnostics
- [ ] **File tree** — Sidebar file browser

### Phase 3: Google Gemini/Vertex Deep Integration (Antigravity-style)
- [ ] **Gemini native API** — Use free 2M tokens/day directly
- [ ] **Vertex AI** — Enterprise Google Cloud models
- [ ] **Google AI Studio** — Model tuning, prompt management
- [ ] **Gemini Vision** — Image/audio/video understanding
- [ ] **Free tier router** — Auto-route cheap tasks to Gemini free tier
- [ ] **Google Workspace** — Drive, Docs, Sheets read/write

### Phase 4: Advanced Features
- [ ] **MCP server first-class** — Built-in MCP tools (filesystem, git, etc.)
- [ ] **Voice mode** — Speech-to-text + text-to-speech
- [ ] **Session restore** — Pick up where you left off
- [ ] **Project context** — Auto-index project for better code understanding
- [ ] **Agent delegation** — Spawn sub-agents for heavy tasks

## Architecture
```
uta --tui
├── ink/          React components for terminal UI
│   ├── ChatPane         Agent conversation
│   ├── EditorPane       File editor with syntax highlighting
│   ├── DiagnosticsPane  LSP errors/warnings
│   ├── FileTree         Sidebar file browser
│   └── StatusBar        Model/cost/mode indicators
├── vim/          Modal editing engine
│   ├── modes            Insert / Normal / Visual / Command
│   └── keybindings      Vim key maps
├── services/
│   ├── lsp/             LSP client for real-time diagnostics
│   ├── gemini/          Google Gemini/Vertex integration
│   └── mcp/             MCP server management
└── tools/
    ├── inline_edit.py    Cursor-style inline edits
    ├── diff_view.py      Side-by-side diff
    └── code_context.py   Project-level code understanding
```

## Files to Create (10-15 new files, ~3,000 lines)
```
uta/
├── tui.py                    # TUI entry point
├── tui/
│   ├── __init__.py
│   ├── app.py                # Main Ink app
│   ├── chat_pane.py          # Chat interface
│   ├── editor_pane.py        # File editor
│   ├── diag_pane.py          # LSP diagnostics
│   ├── file_tree.py          # File browser
│   ├── status_bar.py         # Status bar
│   ├── keybindings.py        # Key binding engine
│   └── vim.py                # Vim modes
├── services/lsp.py           # LSP client
└── services/gemini.py        # Gemini/Vertex integration
```

## Dependencies
- `ink` (Python ink for terminal React) or `textual` (rich TUI)
- `pygls` or `pylsp` for LSP
- `google-generativeai` for Gemini API
- `pygments` for syntax highlighting
- `prompt_toolkit` for input handling
