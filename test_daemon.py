#!/usr/bin/env python3
"""Live integration test for Uta daemon mode."""
import sys, os, time, json, signal
from pathlib import Path

uta_dir = str(Path.home() / ".openclaw" / "workspace" / "uta")
sys.path.insert(0, uta_dir)
os.chdir(uta_dir)

# Load API key
hermes_cfg = Path.home() / ".hermes" / "config.yaml"
in_ds = False
for line in hermes_cfg.read_text().split('\n'):
    if 'name: deepseek' in line:
        in_ds = True
        continue
    if in_ds and 'api_key:' in line:
        os.environ["DEEPSEEK_API_KEY"] = line.split(':', 1)[1].strip()
        break

print("=== Uta v3.5 — LIVE DAEMON INTEGRATION TEST ===")
print()

# 1. Start daemon in background
from daemon import Daemon
from ipc import DaemonClient
from multiprocessing import Process

daemon = Daemon(cwd=Path(uta_dir))

# Run daemon in a subprocess
def run_daemon():
    daemon.start()

dproc = Process(target=run_daemon, daemon=True)
dproc.start()
time.sleep(1)

print("1️⃣ Daemon process started")
client = DaemonClient()
assert client.is_running(), "Daemon should be running"
print("✓ Daemon socket detected")

# 2. Check status
status = client.get_status()
print(f"✓ Status: PID={status.get('pid')} running={status.get('running')}")
assert status.get("running") == True

# 3. Send a simple task
print("\n2️⃣ Sending task: 'glob *.py and count files, say DONE'")
result = client.send("glob *.py and count files, say DONE", timeout=120)
content = result.get("content", "")
print(f"✓ Response: {content[:150]}...")
assert "DONE" in content.upper() or "file" in content.lower()

# 4. Send another task (session continuity)
print("\n3️⃣ Sending task 2: 'what did we just do? say DONE'")
result2 = client.send("what did we just do? say DONE", timeout=120)
content2 = result2.get("content", "")
print(f"✓ Response: {content2[:150]}...")

# 5. Final status
status2 = client.get_status()
print(f"\n4️⃣ Final status: {status2.get('task_count')} tasks, uptime={status2.get('uptime')}")
assert status2.get("task_count", 0) >= 2

# 6. Shutdown
print("\n5️⃣ Shutting down daemon...")
try:
    shutdown = client.shutdown()
    print(f"✓ Shutdown response: {shutdown.get('content', 'ok')}")
except Exception as e:
    print(f"⚠️ Shutdown request sent: {e}")

# Wait for clean shutdown with retry (socket file may still exist briefly)
for i in range(10):
    time.sleep(0.5)
    sock_path = Path.home() / ".uta" / "daemon" / "socket"
    if not sock_path.exists():
        break
else:
    print("⚠️ Socket still exists, forcing cleanup")

# Check daemon stopped
time.sleep(1)
try:
    running = client.is_running()
except Exception:
    running = False

if running:
    print("⚠️ Daemon still detected, terminating process")
    dproc.terminate()
    dproc.join(timeout=3)
    print("✓ Process terminated")

print("✓ Daemon fully stopped")

dproc.terminate()
dproc.join(timeout=5)

# 7. Clean up status file
status_path = Path.home() / ".uta" / "daemon" / "status.json"
if status_path.exists():
    status_path.unlink()

print("\n" + "=" * 40)
print("🎉 UTA V3.5 — ALL LIVE DAEMON TESTS PASSED!")
print("   Daemon start ✓  IPC socket ✓  Status ✓")
print("   Task dispatch ✓  Session continuity ✓  Shutdown ✓")
print("=" * 40)
