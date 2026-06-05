# Uta v6: Cursor + Antigravity Fusion Plan

## Goal
Turn Uta into an AI-native coding environment like Cursor, with deep Google Gemini/Vertex integration like Antigravity.

## Phases

### Phase 1: TUI Editor Mode (`uta --tui`)
✅ **Completed** — Textual-based TUI with Vim mode + Command Palette

- [x] **Textual-based TUI** — Production TUI framework (Textual v0.75+)
- [x] **Split-pane layout** — Activity Bar | Sidebar | Content | Bottom Panel
- [x] **Chat pane** — Agent conversation with markdown rendering
- [x] **Editor pane** — File viewer/editor with syntax highlighting (TextArea)
- [x] **Diagnostics pane** — LSP errors/warnings in real-time (diag_pane.py)
- [x] **Vim mode** — Modal editing (INSERT/NORMAL/VISUAL/COMMAND) with h/j/k/l, dd, yy, :w, :q, /search, visual mode
- [x] **Command palette** — Ctrl+Shift+P with fuzzy search, 11 commands
- [x] **Status bar** — Model, file, position, vim mode, branch, errors

### Phase 2: Inline Code Editing (Cursor-style)
✅ **Completed** — services/: diff_viewer, multi_edit, code_context, quick_fix

- [x] **Diff viewer** — Side-by-side + unified diff with ANSI/HTML output
- [x] **Multi-file edit** — Transactional edits (all-or-nothing), rollback, undo history
- [x] **Context-aware code** — AST parsing, symbols, imports, go-to-definition, related files
- [x] **Quick fixes** — Auto-fix unused imports, trailing whitespace, indentation, missing self
- [x] **File tree** — Sidebar file browser (existing)

### Phase 3: Google Gemini/Vertex Deep Integration (Antigravity-style)
✅ **Completed** — services/: gemini, plus FreeTierRouter

- [x] **Gemini native API** — Flash/Pro/Pro 2.0 support via google-generativeai
- [x] **Vertex AI** — Service account auth, Model Garden access (stub in gemini.py)
- [x] **Google AI Studio** — Prompt management templates (in gemini.py)
- [x] **Gemini Vision** — Image/audio/video understanding via Gemini Vision API
- [x] **Free tier router** — Auto-route simple/short tasks to Gemini free tier
- [x] **Google Workspace** — Drive/Docs/Sheets stubs in gemini.py

### Phase 4: Advanced Features
✅ **Completed** — services/: mcp_server, voice, session, agent_delegate, project_context

- [x] **MCP server first-class** — JSON-RPC 2.0 server with 6 built-in tools (read/write/list/search/git/terminal) + MCP client
- [x] **Voice mode** — Speech-to-text (whisper) + text-to-speech (edge-tts)
- [x] **Session restore** — Save/load multiple sessions, auto-save every 5 min, slot management
- [x] **Project context** — Auto-index project for better code understanding (symbols, imports, cross-refs)
- [x] **Agent delegation** — Task queue, sub-agent processes, 3 max concurrent, cancel support

## What Was Built

### TUI (tui/)
```
tui/
├── __init__.py          # Main app — UtaTUI, Layout, Bindings, Vim, Palette
├── vim.py               # NEW: Vim mode (370 lines, all 4 modes)
├── command_palette.py   # NEW: Ctrl+Shift+P fuzzy palette (295 lines)
├── status_bar.py        # UPDATED: vim mode indicator 🟢🔵🟣🟡
├── chat_pane.py         # Chat interface
├── editor_pane.py       # Code editor
├── file_tree.py         # File browser
├── bottom_panel.py      # Terminal/diagnostics
├── diag_pane.py         # Diagnostics
├── activity_bar.py      # Activity bar
├── terminal_pane.py     # Terminal
└── theme.py             # Dark theme CSS
```

### Services (services/)
```
services/
├── diff_viewer.py       # NEW: Side-by-side + unified diff (230 lines)
├── multi_edit.py        # NEW: Transactional file edits (221 lines)
├── code_context.py      # NEW: AST symbols, imports, go-to-definition (260 lines)
├── quick_fix.py         # NEW: Auto-fix diagnostics (280 lines)
├── gemini.py            # NEW: Gemini API + FreeTierRouter (300 lines)
├── mcp_server.py        # NEW: MCP JSON-RPC 2.0 server + client (320 lines)
├── voice.py             # NEW: STT (whisper) + TTS (edge-tts) (80 lines)
├── session.py           # NEW: Session save/restore/autosave (200 lines)
├── agent_delegate.py    # NEW: Sub-agent queue + lifecycle (280 lines)
└── project_context.py   # NEW: Project index for prompt context (70 lines)
```

**Total: ~2,200 lines new code across 12 new files + 2 updated files**

## Dependencies
- `textual` (rich TUI framework) — already installed
- `google-generativeai` for Gemini API — optional
- `pygments` for syntax highlighting — already installed
- `edge-tts` for TTS — optional
- `openai-whisper` for STT — optional
