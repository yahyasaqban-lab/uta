# Verified facts

Drafted from the founder's own earlier notes, which may be out of date. **Every row is UNVERIFIED until you check it.** Add the source and date, then change the status to `verified`.

| Product | Fact | Source | Checked | Status |
|---|---|---|---|---|
| Uta | Open-source local-first AI coding agent platform by HayulaLab | `README.md`, `pyproject.toml` | 2026-12-23 | verified |
| Uta (version) | Version `7.2.2`, requires Python `>=3.9` | `pyproject.toml`, `src-tauri/tauri.conf.json`, `vscode-extension/package.json` | 2026-12-23 | verified |
| Uta (license & pricing) | MIT License; free, zero subscription, no vendor lock-in (runs free local models or user-provided API keys) | `LICENSE`, `pyproject.toml`, `README.md` | 2026-12-23 | verified |
| Uta (surfaces & platforms) | 6 core surfaces (Terminal, Chat, Textual TUI, Web GUI/API, CLI, Daemon with Telegram & Discord gateways), plus Tauri v2 Desktop app (macOS, Windows, Linux), VS Code extension (`.vsix`), and Chrome side-panel extension | `README.md`, `src-tauri/tauri.conf.json`, `config.py` | 2026-12-23 | verified |
| Uta (models & offline mode) | Model-agnostic across local providers (Ollama, Hayula/SAIF, llama.cpp, MLX/oMLX, vLLM, LM Studio, Jan, KoboldCpp, LocalAI) and cloud APIs (Anthropic Claude, OpenAI, Google Gemini, DeepSeek, Mistral, Groq, OpenRouter, xAI, Together, Fireworks, DashScope); offline only when configured with a local provider | `config.py`, `core.py` | 2026-12-23 | verified |
| Uta (agent capabilities) | Workspace file/edit/search/shell/git tools, LSP diagnostics, MCP client & `uta-mcp` server, lifecycle hooks (`hooks.json`), commands-as-markdown (`~/.uta/commands/`), persistent local memory (`~/.uta/memory/`), scheduler, and 116 bundled on-demand `SKILL.md` skills | `core.py`, `tools/`, `skills/` | 2026-12-23 | verified |
| Hayula Labs | Local-first AI infrastructure for the MENA region | | | UNVERIFIED |
| Hayula Agent | Version 0.3.0 | | | UNVERIFIED |
| Hayula IDE | Version 1.127.0, for macOS, Linux and Windows | | | UNVERIFIED |
| Hayula Skills | Version 1.0.0 published | | | UNVERIFIED |
| Rushd | Decision-support platform at rushd.hayula.xyz | | | UNVERIFIED |
| Averroes-7B-v2 | LoRA fine-tune, rank 64. Base model: FILL IN | | | UNVERIFIED |

## To fill in

Supported platforms and minimum hardware, license for each product, pricing, support contact, which components can call a cloud provider, data stored and where, known limitations.
