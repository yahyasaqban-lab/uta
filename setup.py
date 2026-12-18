#!/usr/bin/env python3
"""
Uta Setup & Installer — Cross-platform build system

Usage:
  python3 setup.py              # Build everything (web + Tauri app + plugins)
  python3 setup.py install       # Build + install to system
  python3 setup.py deb           # Build .deb only
  python3 setup.py rpm           # Build .rpm only
  python3 setup.py appimage      # Build AppImage (Linux)
  python3 setup.py dmg           # Build .dmg (macOS, requires macOS)
  python3 setup.py msi           # Build .msi (Windows, requires Windows)
  python3 setup.py dev           # Start dev mode (web + backend)
  python3 setup.py clean         # Clean all artifacts

The resulting installers are put in dist/
"""

import os, sys, subprocess, shutil, platform, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
SRC_TAURI = ROOT / "src-tauri"
WEB = ROOT / "web"
PLUGINS = ROOT / "plugins"

SYSTEM = platform.system().lower()

def run(cmd, cwd=None, **kw):
    print(f"  $ {cmd}")
    subprocess.check_call(cmd, shell=True, cwd=cwd or ROOT, **kw)

def banner(text):
    print(f"\n{'='*60}")
    print(f"  {text}")
    print('='*60)

def build_web():
    banner("Building Web Frontend")
    run("npm install", cwd=WEB)
    run("npm run build", cwd=WEB)

def build_plugins():
    banner("Building Rust Plugin Host + Examples")
    try:
        if os.name == 'nt':
            # Windows: cargo build directly (no make), skip on failure (optional examples)
            run("cargo build --release", cwd=PLUGINS / "uta-plugin-host")
            run("cargo build --release", cwd=PLUGINS / "examples/hello-plugin")
        else:
            run("make all", cwd=PLUGINS)
    except Exception as e:
        print(f"  ⚠ Plugin build skipped: {e}")
        print("  (plugins are optional, continuing...)")

def build_tauri():
    banner(f"Building Tauri Desktop App ({SYSTEM})")
    os.makedirs(DIST, exist_ok=True)
    
    target_bundles = []
    if "deb" in sys.argv:
        target_bundles = ["deb"]
    elif "rpm" in sys.argv:
        target_bundles = ["rpm"]
    elif "appimage" in sys.argv:
        target_bundles = ["appimage"]
    elif "dmg" in sys.argv:
        target_bundles = ["dmg"]
    elif "msi" in sys.argv:
        target_bundles = ["msi"]
    else:
        # Build all supported for the current platform
        if SYSTEM == "linux":
            target_bundles = ["deb", "rpm"]
        elif SYSTEM == "darwin":
            target_bundles = ["dmg"]
        elif SYSTEM == "windows":
            target_bundles = ["msi", "nsis"]
    
    bundle_arg = f"--bundles {','.join(target_bundles)}" if target_bundles else ""
    run(f"npx -y @tauri-apps/cli@^2 build {bundle_arg}", cwd=ROOT)
    
    # Copy artifacts to dist/
    bundle_dir = SRC_TAURI / "target/release/bundle"
    for fmt in target_bundles:
        src = bundle_dir / fmt
        if src.exists():
            for f in src.glob("*"):
                if f.is_file():
                    dst = DIST / f.name
                    shutil.copy2(f, dst)
                    print(f"  📦 {dst} ({human_size(dst)})")
    
    # Also copy the binary
    bin_src = SRC_TAURI / "target/release/uta"
    if bin_src.exists():
        shutil.copy2(bin_src, DIST / "uta")
        print(f"  📦 {DIST / 'uta'} ({human_size(DIST / 'uta')})")

def build_all():
    build_web()
    build_plugins()
    build_tauri()

def install():
    banner("Installing Uta to System")
    
    if SYSTEM == "linux":
        deb_files = list(DIST.glob("*.deb"))
        if deb_files:
            run(f"sudo dpkg -i {deb_files[0]}")
        else:
            # Manual install
            bin_dir = Path.home() / ".local/bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            
            # Binary
            bin_src = DIST / "uta"
            if bin_src.exists():
                shutil.copy2(bin_src, bin_dir / "uta")
                os.chmod(bin_dir / "uta", 0o755)
                print(f"  ✅ Binary installed to {bin_dir / 'uta'}")
            
            # Desktop entry
            desktop_dir = Path.home() / ".local/share/applications"
            desktop_dir.mkdir(parents=True, exist_ok=True)
            desktop_file = ROOT / "uta.desktop"
            if desktop_file.exists():
                shutil.copy2(desktop_file, desktop_dir / "uta.desktop")
                print(f"  ✅ Desktop entry installed")
            
            # Plugins
            plugin_dir = Path.home() / ".local/share/uta/plugins"
            for f in (PLUGINS / "examples").glob("**/target/release/*.so"):
                plugin_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, plugin_dir / f.name)
            
            # Plugin binary
            host_bin = PLUGINS / "uta-plugin-host/target/release/uta-plugin"
            if host_bin.exists():
                shutil.copy2(host_bin, bin_dir / "uta-plugin")
                os.chmod(bin_dir / "uta-plugin", 0o755)
        
        # Update desktop database
        run("update-desktop-database ~/.local/share/applications 2>/dev/null || true")
    elif SYSTEM == "darwin":
        dmg_files = list(DIST.glob("*.dmg"))
        if dmg_files:
            print(f"  📦 Open {dmg_files[0]} and drag Uta to Applications")
    elif SYSTEM == "windows":
        msi_files = list(DIST.glob("*.msi"))
        if msi_files:
            run(f"msiexec /i {msi_files[0]}")
        nsis_files = list(DIST.glob("*.exe"))
        if nsis_files:
            print(f"  📦 Run {nsis_files[0]} to install")
    
    print(f"\n  🎉 Uta installed! Run: uta")

def dev():
    banner("Starting Development Mode")
    from concurrent.futures import ThreadPoolExecutor
    
    def run_backend():
        run("python3 server/api.py", cwd=ROOT)
    
    def run_web():
        run("npm run dev", cwd=WEB)
    
    def run_tauri_dev():
        run("npx -y @tauri-apps/cli@^2 dev", cwd=ROOT)
    
    print("  Starting Tauri dev (web + Rust + hot reload)...")
    run("npx -y @tauri-apps/cli@^2 dev", cwd=ROOT)

def clean():
    banner("Cleaning Build Artifacts")
    if DIST.exists():
        shutil.rmtree(DIST)
    for d in [SRC_TAURI / "target"]:
        if d.exists():
            shutil.rmtree(d)
    for d in [WEB / "dist", WEB / "node_modules"]:
        if d.exists():
            shutil.rmtree(d)
    print("  🧹 Cleaned")

def human_size(path):
    size = path.stat().st_size
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"

if __name__ == "__main__":
    os.chdir(ROOT)
    os.makedirs(DIST, exist_ok=True)
    
    if len(sys.argv) == 1:
        build_all()
        print(f"\n  ✅ All builds complete!")
        print(f"  📦 Artifacts in: {DIST}/")
        for f in sorted(DIST.iterdir()):
            print(f"     {f.name} ({human_size(f)})")
    elif sys.argv[1] == "install":
        if not list(DIST.iterdir()):
            build_all()
        install()
    elif sys.argv[1] == "dev":
        dev()
    elif sys.argv[1] == "clean":
        clean()
    elif sys.argv[1] in ("deb", "rpm", "appimage", "dmg", "msi", "nsis"):
        build_web()
        build_plugins()
        build_tauri()
    else:
        print(f"Unknown command: {sys.argv[1]}")
        print("Usage: python3 setup.py [install|deb|rpm|appimage|dmg|msi|dev|clean]")
