# Uta — Multi-Platform Architecture 🐉

## Goal
Uta runs EVERYWHERE: TUI | Web GUI | Desktop App | VS Code IDE | CLI | Browser Extension

## Architecture

```
                    ┌─────────────────────┐
                    │    Uta Core Engine   │  ← Python (existing: agents, Gemini, LSP, files)
                    │   (FastAPI Server)   │  ← NEW: REST + WebSocket API
                    └────────┬────────────┘
                             │
           ┌─────────────────┼─────────────────────┐
           │                 │                      │
     ┌─────▼─────┐   ┌──────▼──────┐   ┌──────────▼──────────┐
     │  TUI v6.6 │   │  Web GUI    │   │  CLI (existing)     │
     │  Textual  │   │  React+Vite │   │  argparse           │
     │  Terminal │   │  Monaco+TW  │   └─────────────────────┘
     └───────────┘   └──────┬──────┘
                            │ Electron wrap
                     ┌──────▼──────┐
                     │ Desktop App │
                     │  VSCode IDE │
                     └──────┬──────┘
                     ┌──────▼──────┐
                     │  Chromium   │
                     │  Extension  │
                     └─────────────┘
```

## Build Order (1 session, no stopping)
1. 📝 Plan + Architecture design
2. 🔧 FastAPI Backend Server (shared by all platforms)
3. 🌐 Web GUI (React + Monaco Editor — Cursor competitor)
4. 🖥️ Desktop App (Electron wrapper)
5. 🔌 Chromium Extension
6. 🖥️ TUI Banner + Polish
7. 🚀 Ship

## Tech Stack
- **Backend:** FastAPI (Python), WebSocket, subprocess
- **Web GUI:** React 18, Vite, Monaco Editor, Tailwind CSS, Radix UI
- **Desktop:** Electron (electron-builder)
- **Extension:** Chrome Manifest V3, side panel
- **TUI:** Textual (already built)
- **CLI:** argparse (already built)
