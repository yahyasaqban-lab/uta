# Hayula Khayal — Stage-by-Stage Production Pipeline

This guide describes the 7-stage local-first 3D anime film workflow executed on your configured GPU render node (`$KHAYAL_GPU_HOST`, tools rooted at `$KHAYAL_GPU_TOOLS`, default `~/tools`). Every stage writes into a structured project directory scaffolded by `scripts/khayal_runner.py init <project>`.

```
<project>/
├── project.json       # Premise, settings, stage statuses & logs
├── 01_plan/           # ViMax script, beat sheet, shot list
├── 02_assets/         # TRELLIS.2 meshes & Blender environment .blend files
├── 03_cast/           # SkinTokens outputs & VRM rigged characters
├── 04_animate/        # Kimodo motion clips & FlowHMR camera/mocap tracks
├── 05_audio/          # GPT-SoVITS dialogue WAVs & ACE-Music soundtrack
├── 06_lipsync/        # Rhubarb viseme cue files (.json / .fbd)
└── 07_render/         # Raw frames, Practical-RIFE interpolated video, final MP4
```

---

## Stage 1 — Plan & Script (`01_plan/`)
**Tool:** ViMax (`~/tools/ViMax`)

Breaks a story premise into scenes, shots, dialogue beats, and an asset manifest.
```bash
cd ~/tools/ViMax && .venv/bin/python3 main_cli.py plan "<premise>"
```

---

## Stage 2 — Assets & Environments (`02_assets/`)
**Tools:** TRELLIS.2 (`~/tools/TRELLIS.2`), Blender (`blender`), `mcp-for-blender` (`~/tools/mcp-for-blender`)

- Use **TRELLIS.2** for image/text-to-3D hero props and set pieces.
- Use **Blender** over `khayal-blender` MCP (`tools/mcp-blender-bridge.sh`) to lay out scenes, lighting rigs, cameras, and cel/toon shaders.
- *Note:* Full TRELLIS.2 mesh baking needs the `o-voxel` submodule plus `cumesh`/`flex_gemm` CUDA extensions; `install-gpu-node.sh` installs the core generation stack first.

---

## Stage 3 — Cast & Character Rigs (`03_cast/`)
**Tools:** SkinTokens (`~/tools/SkinTokens`), VRM Add-on for Blender

- **SkinTokens** generates character skinning tokens from static meshes.
- **VRM Add-on** handles humanoid anime rigs directly inside Blender.
- *Note:* `bpy` has no Python 3.14 wheel, so keep SkinTokens' core token pass in its `.venv` and run Blender rigging steps inside Blender's bundled Python.

---

## Stage 4 — Animation & Mocap (`04_animate/`)
**Tools:** Kimodo (`~/tools/kimodo`), FlowHMR (`~/tools/flowhmr`)

- **Kimodo** — text-to-3D skeletal motion synthesis. Requires `scripts/kimodo-torch216.patch` on PyTorch 2.16+ (removes deprecated `@torch.jit.script` decorators in `kimodo/skeleton/kinematics.py`).
- **FlowHMR** — recovers camera trajectory and 3D human motion from reference video.

---

## Stage 5 — Voice & Music (`05_audio/`)
**Tools:** GPT-SoVITS (`~/tools/GPT-SoVITS`), ACE-Music-V1-Flash (`~/tools/ace/ACE.AppImage`)

- **GPT-SoVITS** — voice cloning and character TTS. Use `api_v2.py` or inference scripts (`gradio<5` web UI is incompatible with Python 3.14).
- **ACE-Music-V1-Flash** — soundtrack and song generation via AppImage (downloads weights on first run; check free disk with `df -h` first).

---

## Stage 6 — Lip Sync (`06_lipsync/`)
**Tool:** Rhubarb Lip Sync (`~/tools/rhubarb-lip-sync/cli-build/rhubarb/rhubarb`)

Generates mouth-shape viseme timings from dialogue WAV files:
```bash
~/tools/rhubarb-lip-sync/cli-build/rhubarb/rhubarb -f json -o 06_lipsync/shot01.json 05_audio/shot01.wav
```
Core CLI v1.14.0 is built from source (Spine plugin is skipped because Java is not required).

---

## Stage 7 — Interpolate, Assemble & Render (`07_render/`)
**Tools:** Practical-RIFE (`~/tools/Practical-RIFE`), OpenMontage (`~/tools/OpenMontage`), Blender

1. Render scene passes in Blender (`blender -b scene.blend -a` or via `khayal-blender` MCP).
2. Smooth frame rate with Practical-RIFE:
   ```bash
   cd ~/tools/Practical-RIFE && .venv/bin/python3 inference_video.py --video <in.mp4> --output <out.mp4> --exp 1
   ```
3. Assemble final shots, dialogue, music, and titles via `OpenMontage` or `ffmpeg`.

---

## Resident Blender MCP Session

The `khayal-blender` MCP bridge connects to Blender's MCP addon listening on `127.0.0.1:${KHAYAL_BLENDER_PORT:-9876}` on the GPU node. Because headless Blender exits immediately once a script finishes, keep it resident using `scripts/blender-mcp-session.py` (managed automatically by `khayal_runner.py`):

```bash
# From the orchestrator:
python3 scripts/khayal_runner.py blender start
python3 scripts/khayal_runner.py blender status
python3 scripts/khayal_runner.py blender stop
```
