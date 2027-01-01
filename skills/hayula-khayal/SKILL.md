---
name: hayula-khayal
description: Orchestrate Hayula Khayal (هيولى خيال), Hayula AI Lab's local-first 3D anime film production pipeline on a remote or local CUDA GPU render node — driving ViMax, TRELLIS.2, Blender MCP, SkinTokens/VRM, Kimodo, FlowHMR, GPT-SoVITS, ACE-Music, Rhubarb Lip Sync, Practical-RIFE, and OpenMontage. Use when creating, rigging, animating, voicing, lip-syncing, or rendering 3D anime films on a GPU render node.
---

# Hayula Khayal · هيولى خيال — 3D Anime Film Pipeline

Orchestrate local-first 3D anime film production from a lightweight agent box (**Uta**, **Hayula Agents**, or **agy**) onto a dedicated CUDA GPU render node over SSH — or locally on the GPU node itself.

> **Never hardcode personal hostnames or private IPs.** Always read the GPU render node from `KHAYAL_GPU_HOST` (configured in `~/.config/khayal/env` or `~/.uta/secrets.env`), tools root from `KHAYAL_GPU_TOOLS` (default `$HOME/tools`), and Blender MCP port from `KHAYAL_BLENDER_PORT` (default `9876`).

## Tool Inventory (GPU Node `$KHAYAL_GPU_TOOLS/`)

| Stage | Tool | Path | Run with |
|---|---|---|---|
| 1. Plan | ViMax | `ViMax/` | `.venv/bin/python3 main_cli.py plan "<premise>"` |
| 2. 3D Assets | TRELLIS.2 | `TRELLIS.2/` | `.venv/bin/python3` + repo inference scripts |
| 2/7. Scene & Render | Blender + `mcp-for-blender` | `mcp-for-blender/` | MCP server `khayal-blender` via `scripts/mcp-blender-bridge.sh` |
| 3. Character | SkinTokens + VRM | `SkinTokens/` | `.venv/bin/python3` (`bpy` rigging runs inside Blender) |
| 4. Motion | Kimodo (text → 3D motion) | `kimodo/` | `.venv/bin/python3` (patched for PyTorch 2.16+) |
| 4. Mocap | FlowHMR (video → 3D mocap) | `flowhmr/` | `.venv/bin/python3` |
| 5. Voice | GPT-SoVITS | `GPT-SoVITS/` | `.venv/bin/python3 api_v2.py` / inference scripts |
| 5. Music | ACE-Music-V1-Flash | `ace/ACE.AppImage` | `./ACE.AppImage` (first run downloads weights) |
| 6. Lip-Sync | Rhubarb Lip Sync 1.14.0 | `rhubarb-lip-sync/cli-build/rhubarb/rhubarb` | `./rhubarb -f json -o out.json audio.wav` |
| 7. Frame Interp | Practical-RIFE | `Practical-RIFE/` | `.venv/bin/python3 inference_video.py` |
| 7. Assembly | OpenMontage | `OpenMontage/` | `.venv/bin/python3` |

## Bundled Scripts & References

- `scripts/khayal_runner.py` — End-to-end orchestrator (`doctor`, `init`, `blender start|stop|status`, `run`, `status`)
- `scripts/mcp-blender-bridge.sh` — Env-driven SSH/local stdio MCP bridge for `mcp-for-blender`
- `scripts/install-gpu-node.sh` — User-space GPU node installer (`--only`, `--dry-run`, no `sudo`)
- `scripts/blender-mcp-session.py` — Resident Blender MCP session keeper (`:9876`)
- `scripts/kimodo-torch216.patch` — PyTorch 2.16+ `@torch.jit.script` removal patch
- `references/PIPELINE.md` — Full 7-stage commands and project layout
- `references/GPU-NODE-QUIRKS.md` — Python 3.14, PEP 668, cmake, PyTorch 2.16, VRAM & disk guardrails

## Standard Workflow

1. **Check node readiness first:**
   ```bash
   python3 scripts/khayal_runner.py doctor
   ```
2. **Scaffold a project:**
   ```bash
   python3 scripts/khayal_runner.py init my-film --premise "Your story premise"
   ```
3. **Start resident Blender MCP session & register bridge (if using Blender MCP):**
   ```bash
   python3 scripts/khayal_runner.py blender start
   # In Uta:
   mcp_add("khayal-blender", "/path/to/scripts/mcp-blender-bridge.sh")
   ```
4. **Run stages in order** (preview with `--dry-run` first):
   `plan → assets → cast → animate → voice → music → lipsync → interpolate → render`
   ```bash
   python3 scripts/khayal_runner.py run my-film --stage plan
   python3 scripts/khayal_runner.py status my-film
   ```

## Operational Rules

- **GPU work stays on the GPU node.** Keep the orchestrator lightweight and free of large checkpoints or renders.
- **Check VRAM & disk before heavy jobs:** Verify `nvidia-smi` (other services like ComfyUI/Ollama may hold VRAM) and `df -h` before downloading models or rendering.
- **Never leave resident LLMs on the GPU render node** during 3D/video jobs.
- **Long jobs:** Launch asynchronously (`nohup ... > /tmp/khayal-<job>.log 2>&1 &`) and poll logs rather than blocking SSH.
- **Code-only fallback:** If no GPU node or Blender install is available, use the `video-3d-director` skill for zero-GPU procedural 3D rendering instead.
