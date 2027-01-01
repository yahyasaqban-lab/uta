#!/usr/bin/env python3
"""Hayula Khayal — End-to-End 3D Anime Film Pipeline Orchestrator.

Zero-dependency Python 3.9+ CLI that coordinates a local-first 7-stage 3D anime
film workflow between a lightweight orchestrator (Uta / Hayula Agents / agy)
and a CUDA GPU render node over SSH (or locally with `--local`).

Commands:
  khayal_runner.py doctor
  khayal_runner.py init <project_dir> --premise "story idea" [--title "Title"]
  khayal_runner.py blender start|stop|status [--local]
  khayal_runner.py run <project_dir> [--stage plan|assets|cast|animate|voice|music|lipsync|interpolate|render|all] [--dry-run] [--local]
  khayal_runner.py status <project_dir>
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

STAGES = [
    ("plan", "01_plan", "ViMax script & shot plan"),
    ("assets", "02_assets", "TRELLIS.2 / Blender MCP 3D assets"),
    ("cast", "03_cast", "SkinTokens & VRM character rigs"),
    ("animate", "04_animate", "Kimodo motion & FlowHMR mocap"),
    ("voice", "05_audio", "GPT-SoVITS voice synthesis"),
    ("music", "05_audio", "ACE-Music-V1-Flash soundtrack"),
    ("lipsync", "06_lipsync", "Rhubarb Lip Sync visemes"),
    ("interpolate", "07_render", "Practical-RIFE frame interpolation"),
    ("render", "07_render", "Blender final render & montage"),
]

STAGE_NAMES = [s[0] for s in STAGES]
PROJECT_DIRS = sorted({s[1] for s in STAGES})

REQUIRED_TOOLS = [
    ("ViMax", "ViMax/.venv/bin/python3"),
    ("TRELLIS.2", "TRELLIS.2/.venv/bin/python3"),
    ("SkinTokens", "SkinTokens/.venv/bin/python3"),
    ("Kimodo", "kimodo/.venv/bin/python3"),
    ("FlowHMR", "flowhmr/.venv/bin/python3"),
    ("GPT-SoVITS", "GPT-SoVITS/.venv/bin/python3"),
    ("ACE-Music", "ace/ACE.AppImage"),
    ("Rhubarb", "rhubarb-lip-sync/cli-build/rhubarb/rhubarb"),
    ("Practical-RIFE", "Practical-RIFE/.venv/bin/python3"),
    ("OpenMontage", "OpenMontage/.venv/bin/python3"),
    ("mcp-for-blender", "mcp-for-blender/.venv/bin/python3"),
]


def _load_env_file(path: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    if not path.is_file():
        return found
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.removeprefix("export ").strip()
        v = v.strip().strip('"').strip("'")
        if k in ("KHAYAL_GPU_HOST", "KHAYAL_GPU_TOOLS", "KHAYAL_BLENDER_PORT", "KHAYAL_WORKDIR"):
            found[k] = v
    return found


def load_config(local_override: bool = False) -> dict[str, str]:
    """Load GPU node configuration from env, ~/.config/khayal/env, and ~/.uta/secrets.env."""
    merged: dict[str, str] = {}
    for candidate in (
        Path.home() / ".uta" / "secrets.env",
        Path(os.environ.get("KHAYAL_ENV_FILE") or (Path.home() / ".config" / "khayal" / "env")),
    ):
        merged.update(_load_env_file(candidate))
    for key in ("KHAYAL_GPU_HOST", "KHAYAL_GPU_TOOLS", "KHAYAL_BLENDER_PORT", "KHAYAL_WORKDIR"):
        if os.environ.get(key):
            merged[key] = os.environ[key]
    host = "local" if local_override else merged.get("KHAYAL_GPU_HOST", "")
    tools = merged.get("KHAYAL_GPU_TOOLS", "$HOME/tools")
    port = merged.get("KHAYAL_BLENDER_PORT", "9876")
    workdir = merged.get("KHAYAL_WORKDIR", "$HOME/khayal-projects")
    return {
        "host": host,
        "tools": tools,
        "port": port,
        "workdir": workdir,
    }


def _is_local(cfg: dict[str, str]) -> bool:
    return cfg["host"] in ("local", "localhost", "127.0.0.1")


def _run_target(cfg: dict[str, str], shell_cmd: str, dry_run: bool = False, timeout: int = 300) -> tuple[int, str, str]:
    """Execute a shell command locally or on the configured GPU render node via SSH."""
    if dry_run:
        target = "local" if _is_local(cfg) else (cfg["host"] or "<KHAYAL_GPU_HOST>")
        return 0, f"[dry-run:{target}] {shell_cmd}", ""
    if _is_local(cfg):
        p = subprocess.run(["bash", "-lc", shell_cmd], capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    if not cfg["host"]:
        return 2, "", (
            "KHAYAL_GPU_HOST is not configured. Set it in ~/.config/khayal/env "
            "(e.g. KHAYAL_GPU_HOST=\"my-gpu-node\") or pass --local."
        )
    cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=10",
        "-o", "ServerAliveInterval=30",
        cfg["host"],
        shell_cmd,
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def cmd_init(args: argparse.Namespace) -> int:
    proj_dir = Path(args.project).expanduser().resolve()
    proj_dir.mkdir(parents=True, exist_ok=True)
    for sub in PROJECT_DIRS:
        (proj_dir / sub).mkdir(parents=True, exist_ok=True)

    manifest_path = proj_dir / "project.json"
    if manifest_path.exists() and not args.force:
        print(f"Project already initialized at {manifest_path} (use --force to overwrite).")
        return 1

    manifest: dict[str, Any] = {
        "schema": "hayula-khayal/v1",
        "title": args.title or proj_dir.name,
        "premise": args.premise,
        "fps": args.fps,
        "aspect": args.aspect,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
        "stages": {
            name: {"dir": folder, "description": desc, "status": "pending", "last_run": None, "note": ""}
            for name, folder, desc in STAGES
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"✓ Initialized Hayula Khayal project: {proj_dir}")
    print(f"  Title:   {manifest['title']}")
    print(f"  Premise: {manifest['premise']}")
    print(f"  Stages:  {len(STAGES)} ready ({', '.join(STAGE_NAMES)})")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    proj_dir = Path(args.project).expanduser().resolve()
    manifest_path = proj_dir / "project.json"
    if not manifest_path.is_file():
        print(f"Error: no project.json found in {proj_dir}", file=sys.stderr)
        return 1
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    print(f"🎬 {m.get('title', proj_dir.name)} ({m.get('aspect', '16:9')} @ {m.get('fps', 24)}fps)")
    print(f"   Premise: {m.get('premise', '')}")
    print()
    icons = {"done": "✅", "dry-run": "🧪", "running": "⏳", "failed": "❌", "pending": "⬜"}
    for name, folder, desc in STAGES:
        st = m.get("stages", {}).get(name, {})
        state = st.get("status", "pending")
        note = f" — {st['note']}" if st.get("note") else ""
        print(f"  {icons.get(state, '•')} {name:<12} [{folder}]  {desc} ({state}){note}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = load_config(local_override=args.local)
    print("🐉 Hayula Khayal — Render Node Health Check")
    print(f"   Target host:   {cfg['host'] or '(unset — set KHAYAL_GPU_HOST)'}")
    print(f"   Tools root:    {cfg['tools']}")
    print(f"   Blender port:  {cfg['port']}")
    if not cfg["host"]:
        print("\n❌ KHAYAL_GPU_HOST is not set. Add it to ~/.config/khayal/env or pass --local.")
        return 1

    probe_lines = [
        'echo "HOST=$(hostname)"',
        'echo "PYTHON=$(python3 --version 2>&1)"',
        'echo "BLENDER=$(blender --version 2>/dev/null | head -n1 || echo missing)"',
        'echo "GPU=$(nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader 2>/dev/null || echo unavailable)"',
        'echo "DISK=$(df -h "$HOME" | awk \'NR==2 {print $4 " free (" $5 " used)"}\')"',
        f'TOOLS={cfg["tools"]}',
        f'if ss -tln 2>/dev/null | grep -q ":{cfg["port"]} "; then echo "BLENDER_MCP=listening"; else echo "BLENDER_MCP=stopped"; fi',
    ]
    for label, rel in REQUIRED_TOOLS:
        probe_lines.append(f'if [ -e "$TOOLS/{rel}" ]; then echo "TOOL:{label}=ok"; else echo "TOOL:{label}=missing"; fi')

    rc, out, err = _run_target(cfg, "; ".join(probe_lines), dry_run=args.dry_run, timeout=30)
    if args.dry_run:
        print(out)
        return 0
    if rc != 0:
        print(f"\n❌ Could not reach GPU node: {err or out}")
        return rc

    print()
    for line in out.splitlines():
        if line.startswith("TOOL:"):
            name, state = line[5:].split("=", 1)
            mark = "✅" if state == "ok" else "⚠️"
            print(f"  {mark} {name:<18} {state}")
        else:
            print(f"  • {line}")
    return 0


def cmd_blender(args: argparse.Namespace) -> int:
    cfg = load_config(local_override=args.local)
    port = cfg["port"]
    session_script = Path(__file__).resolve().parent / "blender-mcp-session.py"
    remote_script = "/tmp/khayal-blender-mcp-session.py"
    pidfile = "/tmp/khayal-blender-mcp.pid"
    logfile = "/tmp/khayal-blender-mcp.log"

    if args.action == "status":
        check_cmd = (
            f'if [ -f {pidfile} ] && kill -0 "$(cat {pidfile})" 2>/dev/null; then '
            f'echo "running (pid=$(cat {pidfile}))"; else echo "stopped"; fi; '
            f'ss -tln 2>/dev/null | grep -q ":{port} " && echo "port :{port} listening" || echo "port :{port} closed"'
        )
        rc, out, err = _run_target(cfg, check_cmd, dry_run=args.dry_run, timeout=20)
        print(out or err)
        return rc

    if args.action == "stop":
        stop_cmd = (
            f'if [ -f {pidfile} ]; then kill "$(cat {pidfile})" 2>/dev/null || true; rm -f {pidfile}; '
            f'echo "Stopped Blender MCP session."; else echo "No active Blender MCP PID file."; fi'
        )
        rc, out, err = _run_target(cfg, stop_cmd, dry_run=args.dry_run, timeout=20)
        print(out or err)
        return rc

    # start
    script_body = session_script.read_text(encoding="utf-8") if session_script.is_file() else (
        "import bpy, time\nbpy.ops.preferences.addon_enable(module='addon')\nwhile True: time.sleep(5)\n"
    )
    start_cmd = (
        f"cat > {remote_script} <<'KHAYAL_EOF'\n{script_body}\nKHAYAL_EOF\n"
        f"KHAYAL_BLENDER_PORT={shlex.quote(port)} KHAYAL_BLENDER_PIDFILE={pidfile} "
        f"nohup blender --background --python {remote_script} > {logfile} 2>&1 < /dev/null &\n"
        f"sleep 1 && tail -n 10 {logfile}"
    )
    rc, out, err = _run_target(cfg, start_cmd, dry_run=args.dry_run, timeout=30)
    print(out or err)
    return rc


def _remote_path_expr(path_str: str) -> str:
    """Safely quote a shell path while preserving leading $HOME or ~ expansion."""
    p = str(path_str or "").strip()
    if p == "$HOME" or p == "~":
        return '"$HOME"'
    if p.startswith("$HOME/"):
        return '"$HOME"/' + shlex.quote(p[len("$HOME/"):])
    if p.startswith("~/"):
        return '"$HOME"/' + shlex.quote(p[2:])
    return shlex.quote(p)


def build_stage_command(stage: str, manifest: dict[str, Any], cfg: dict[str, str], remote_proj: str) -> str:
    """Build the shell command for a given pipeline stage on the GPU render node."""
    tools_q = _remote_path_expr(cfg["tools"])
    premise_q = shlex.quote(str(manifest.get("premise") or manifest.get("title") or "anime short"))
    proj_q = _remote_path_expr(remote_proj)
    preflight = 'nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>/dev/null || true; df -h "$HOME" | tail -n1'

    if stage == "plan":
        return (
            f"{preflight}; mkdir -p {proj_q}/01_plan && "
            f"cd {tools_q}/ViMax && .venv/bin/python3 main_cli.py plan {premise_q} "
            f"| tee {proj_q}/01_plan/plan.log"
        )
    if stage == "assets":
        return (
            f"{preflight}; mkdir -p {proj_q}/02_assets && "
            f"echo 'Ready for TRELLIS.2 ({cfg['tools']}/TRELLIS.2) and Blender MCP (:{cfg['port']}) -> {remote_proj}/02_assets'"
        )
    if stage == "cast":
        return (
            f"{preflight}; mkdir -p {proj_q}/03_cast && "
            f"echo 'Ready for SkinTokens ({cfg['tools']}/SkinTokens) + VRM rigging in Blender -> {remote_proj}/03_cast'"
        )
    if stage == "animate":
        return (
            f"{preflight}; mkdir -p {proj_q}/04_animate && "
            f"echo 'Ready for Kimodo ({cfg['tools']}/kimodo) / FlowHMR ({cfg['tools']}/flowhmr) -> {remote_proj}/04_animate'"
        )
    if stage == "voice":
        return (
            f"{preflight}; mkdir -p {proj_q}/05_audio && "
            f"echo 'Ready for GPT-SoVITS api_v2.py ({cfg['tools']}/GPT-SoVITS) -> {remote_proj}/05_audio'"
        )
    if stage == "music":
        return (
            f"{preflight}; mkdir -p {proj_q}/05_audio && "
            f"echo 'Ready for ACE-Music ({cfg['tools']}/ace/ACE.AppImage) -> {remote_proj}/05_audio'"
        )
    if stage == "lipsync":
        return (
            f"mkdir -p {proj_q}/06_lipsync && "
            f"for wav in {proj_q}/05_audio/*.wav; do "
            f'[ -f "$wav" ] || continue; '
            f'base=$(basename "$wav" .wav); '
            f'{tools_q}/rhubarb-lip-sync/cli-build/rhubarb/rhubarb -f json -o {proj_q}/06_lipsync/"$base.json" "$wav"; '
            f"done"
        )
    if stage == "interpolate":
        return (
            f"{preflight}; mkdir -p {proj_q}/07_render && "
            f"cd {tools_q}/Practical-RIFE && "
            f'if [ -f {proj_q}/07_render/raw.mp4 ]; then '
            f'.venv/bin/python3 inference_video.py --video {proj_q}/07_render/raw.mp4 --output {proj_q}/07_render/interp.mp4 --exp 1; '
            f'else echo "No raw.mp4 in {remote_proj}/07_render yet — render in Blender first."; fi'
        )
    if stage == "render":
        return (
            f"{preflight}; mkdir -p {proj_q}/07_render && "
            f'if [ -f {proj_q}/02_assets/scene.blend ]; then '
            f'blender -b {proj_q}/02_assets/scene.blend -o {proj_q}/07_render/frame_#### -a; '
            f'else echo "No scene.blend in {remote_proj}/02_assets yet — build scene via khayal-blender MCP first."; fi'
        )
    raise ValueError(f"Unknown stage: {stage}")


def cmd_run(args: argparse.Namespace) -> int:
    proj_dir = Path(args.project).expanduser().resolve()
    manifest_path = proj_dir / "project.json"
    if not manifest_path.is_file():
        print(f"Error: no project.json in {proj_dir}. Run `init` first.", file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cfg = load_config(local_override=args.local)
    remote_proj = str(proj_dir) if _is_local(cfg) else f"{cfg['workdir']}/{proj_dir.name}"
    selected = STAGE_NAMES if args.stage == "all" else [args.stage]

    overall_rc = 0
    for stage in selected:
        cmd_str = build_stage_command(stage, manifest, cfg, remote_proj)
        print(f"▸ Stage [{stage}]")
        rc, out, err = _run_target(cfg, cmd_str, dry_run=args.dry_run)
        if out:
            print(out)
        if err:
            print(err, file=sys.stderr)
        st = manifest.setdefault("stages", {}).setdefault(stage, {})
        st["last_run"] = _now_iso()
        if args.dry_run:
            st["status"] = "dry-run"
            st["note"] = "previewed command"
        elif rc == 0:
            st["status"] = "done"
            st["note"] = "ok"
        else:
            st["status"] = "failed"
            st["note"] = (err or f"exit {rc}")[:120]
            overall_rc = rc
            if not args.continue_on_error:
                break

    manifest["updated_at"] = _now_iso()
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return overall_rc


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="khayal",
        description="Hayula Khayal — Local-first 3D anime film pipeline orchestrator",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_doc = sub.add_parser("doctor", help="Verify GPU node SSH, VRAM, disk, Blender MCP, and tool venvs")
    p_doc.add_argument("--local", action="store_true", help="Run checks directly on the local machine")
    p_doc.add_argument("--dry-run", action="store_true", help="Print probe command without executing")
    p_doc.set_defaults(func=cmd_doctor)

    p_init = sub.add_parser("init", help="Scaffold a 7-stage Hayula Khayal film project")
    p_init.add_argument("project", help="Path to project directory")
    p_init.add_argument("--premise", required=True, help="Story premise / logline")
    p_init.add_argument("--title", default="", help="Film title (defaults to directory name)")
    p_init.add_argument("--fps", type=int, default=24, help="Target base FPS (default: 24)")
    p_init.add_argument("--aspect", default="16:9", help="Aspect ratio (default: 16:9)")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing project.json")
    p_init.set_defaults(func=cmd_init)

    p_st = sub.add_parser("status", help="Show stage status for a film project")
    p_st.add_argument("project", help="Path to project directory")
    p_st.set_defaults(func=cmd_status)

    p_bl = sub.add_parser("blender", help="Manage the resident Blender MCP session on the GPU node")
    p_bl.add_argument("action", choices=["start", "stop", "status"])
    p_bl.add_argument("--local", action="store_true", help="Manage Blender locally on this machine")
    p_bl.add_argument("--dry-run", action="store_true", help="Print command without executing")
    p_bl.set_defaults(func=cmd_blender)

    p_run = sub.add_parser("run", help="Run one or all pipeline stages")
    p_run.add_argument("project", help="Path to project directory")
    p_run.add_argument("--stage", choices=[*STAGE_NAMES, "all"], default="plan")
    p_run.add_argument("--local", action="store_true", help="Run locally on the GPU node")
    p_run.add_argument("--dry-run", action="store_true", help="Preview commands without running them")
    p_run.add_argument("--continue-on-error", action="store_true", help="Keep running remaining stages on failure")
    p_run.set_defaults(func=cmd_run)

    args = p.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
