# Hayula Khayal — GPU Render Node Quirks & Gotchas

Environment constraints and lessons learned for user-space Linux GPU render nodes running modern Python (3.14), PyTorch 2.16+ CUDA, and Blender 5.x without `sudo`.

---

## 1. User-Space Only (No `sudo`)
- Avoid system `apt`, global `pip`, or root `systemd` units.
- Keep every tool isolated inside `$KHAYAL_GPU_TOOLS/<tool>/.venv` (default `~/tools/<tool>/.venv`).
- Use `nohup ... > /tmp/khayal-<job>.log 2>&1 &` or `tmux` for long renders and poll logs rather than blocking SSH sessions.

## 2. Python 3.14 Compatibility
- **PEP 668** — Always install into per-tool virtual environments (`python3 -m venv`). Only bootstrap user-space `cmake` with `--user --break-system-packages` when `/usr/bin/cmake` is absent.
- **`bpy` wheel unavailable on Py 3.14** — SkinTokens' `rig_package/parser/bpy.py` cannot be imported in the external venv. Run the token pipeline in `.venv` and execute rigging scripts inside Blender's bundled Python.
- **`gradio<5` incompatible with Py 3.14** — GPT-SoVITS's web UI will not install. Use `api_v2.py` or headless inference scripts.
- **`pillow-simd`** — Fails to compile; skip it and install `"pillow>=10,<12"` first.
- **Whole-batch pip rollbacks** — Passing a large `requirements.txt` rolls back every package if a single wheel fails (`pillow`, `python_mecab_ko`, `pydantic-core`). `scripts/install-gpu-node.sh` installs packages individually in a resilient loop so partial incompatibilities never abort working dependencies.

## 3. `cmake` & Pip Build Isolation
- If `cmake` is installed in `~/.local/bin`, pip's isolated build environments strip `PATH` and cannot find it.
- Always export `PATH="$HOME/.local/bin:$PATH"` and pass `--no-build-isolation` when building native extensions (e.g., Kimodo).
- **Rhubarb Lip Sync** builds cleanly with standard Makefiles (`gcc`/`g++`); skip the Java-dependent Spine plugin by targeting only the `rhubarb` subdirectory.

## 4. PyTorch 2.16+ (`@torch.jit.script` removal)
- PyTorch 2.16 removed `@torch.jit.script` support on Kimodo's `kimodo/skeleton/kinematics.py` helpers.
- `scripts/install-gpu-node.sh` automatically applies `scripts/kimodo-torch216.patch` (with an inline Python fallback if upstream line numbers drift). Re-apply after any fresh Kimodo clone.

## 5. VRAM & Disk Discipline
- **Check VRAM first:** Always run `nvidia-smi` before launching TRELLIS.2, Kimodo, GPT-SoVITS, ACE-Music, or Blender Cycles renders. Other services (e.g. ComfyUI or Ollama) may hold VRAM.
- **No resident LLMs on the render node:** Keep LLM inference off the GPU render node while rendering to preserve the full 24 GB VRAM budget.
- **Check disk first:** Run `df -h` before downloading model checkpoints (especially ACE-Music and TRELLIS.2). Keep the orchestrator box free of large media/checkpoints — store renders and assets on the GPU node or shared archive storage.
