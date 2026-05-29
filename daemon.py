"""Uta — Daemon: persistent background agent with heartbeat loop.

Runs as a background process with:
- Unix socket IPC for receiving tasks
- Heartbeat loop (cron, watchers, idle checks)
- Session continuity across tasks
- Status reporting

Usage:
  uta --daemon         # Start daemon
  uta --send "task"    # Send task to running daemon
  uta --status         # Check daemon status
  uta --stop           # Graceful shutdown
"""

import json, os, signal, sys, threading, time, uuid
from datetime import datetime, timedelta
from pathlib import Path

# Add parent to path for imports
UTA_DIR = Path(__file__).resolve().parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from config import Config
from core import Agent
from ipc import DaemonServer, IPC_DIR, STATUS_PATH
from forked_agent import ForkedAgentManager
from auto_dream import AutoDream
from session_memory import SessionMemory
from magic_docs import MagicDocs

HEARTBEAT_INTERVAL = 10  # Seconds between heartbeat checks
MAX_IDLE_MINUTES = 60    # Auto-shutdown if idle this long


class Daemon:
    """Persistent background agent daemon."""

    def __init__(self, cwd: Path | None = None, cfg: Config | None = None):
        self.cwd = cwd or Path.cwd()
        self.cfg = cfg or Config(self.cwd)
        self.agent: Agent | None = None
        self.server = DaemonServer(
            task_handler=self._handle_ipc_task,
            status_handler=self._get_status,
        )
        self.running = False
        self.start_time = None
        self.task_count = 0
        self.last_task_time = None
        self._lock = threading.Lock()
        self._async_results: dict[str, str] = {}
        self._heartbeat_thread: threading.Thread | None = None
        self._watch_thread: threading.Thread | None = None

        # Background services (lazy init)
        self._fork_manager: ForkedAgentManager | None = None
        self._auto_dream: AutoDream | None = None
        self._session_memory: SessionMemory | None = None
        self._magic_docs: MagicDocs | None = None
        self._services_initialized = False

    # ── Lifecycle ──

    def start(self):
        """Start the daemon: init agent, socket server, heartbeat."""
        # Init agent (lazy — first task triggers it)
        print(f"🔄 Uta daemon starting...")
        print(f"   CWD: {self.cwd}")
        print(f"   Socket: {IPC_DIR}/socket")

        self.start_time = datetime.now()
        self.running = True

        # Start socket server
        self.server.start()
        print(f"✅ Socket server listening")

        # Start heartbeat thread
        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._heartbeat_thread.start()
        print(f"✅ Heartbeat active ({HEARTBEAT_INTERVAL}s interval)")

        # Set up signal handlers
        signal.signal(signal.SIGTERM, lambda *a: self.stop())
        signal.signal(signal.SIGINT, lambda *a: self.stop())

        # Write status file
        self._write_status()

        print(f"\n🚀 Uta daemon running (PID: {os.getpid()})")
        print(f"   Send tasks: uta --send \"your task\"")
        print(f"   Check status: uta --status")
        print(f"   Stop: uta --stop")
        print()

        # Accept connections until stopped
        while self.running:
            try:
                self.server.accept_one(timeout=1.0)
            except Exception:
                continue

        self._cleanup()

    def stop(self):
        """Graceful shutdown."""
        print(f"\n🛑 Shutting down Uta daemon...")
        self.running = False
        self.server.stop()
        # Save session state
        self._write_status()
        print(f"✅ Daemon stopped (uptime: {self._uptime()})")

    # ── Heartbeat ──

    def _heartbeat_loop(self):
        """Periodic heartbeat: cron, idle check, status update."""
        while self.running:
            try:
                self._heartbeat_tick()
            except Exception as e:
                print(f"⚠️ Heartbeat error: {e}")
            time.sleep(HEARTBEAT_INTERVAL)

    def _heartbeat_tick(self):
        """Single heartbeat tick."""
        self._write_status()

        # Check idle timeout
        if self.last_task_time and MAX_IDLE_MINUTES > 0:
            idle = (datetime.now() - self.last_task_time).total_seconds() / 60
            if idle > MAX_IDLE_MINUTES:
                print(f"⏰ Idle for {idle:.0f}m — shutting down")
                self.stop()
                return

        # Check cron jobs
        if self.agent:
            try:
                from tools.schedule import Scheduler
                scheduler = Scheduler(self.cfg)
                results = scheduler.check_and_run()
                for r in results:
                    print(f"⏰ Cron: {r}")
                    self._notify(f"Cron: {r}")
            except Exception:
                pass

        # Run background services
        self._tick_background_services()

        # Check file watchers
        try:
            from watcher import WatcherManager
            wm = WatcherManager()
            triggered = wm.check_all()
            for name, action in triggered:
                print(f"👀 Watch [{name}] triggered: {action[:100]}")
                self._notify(f"Watch [{name}]: {action[:200]}")
                if action and not action.startswith("/"):
                    import subprocess
                    subprocess.Popen(["/bin/bash", "-c", action],
                                     cwd=self.cwd, start_new_session=True)
        except Exception:
            pass
            pass

    def _check_watchers(self):
        """Check registered file watchers."""
        for name, watcher in list(self._watchers.items()):
            try:
                result = watcher.check()
                if result:
                    self._notify(f"Watch [{name}]: {result[:200]}")
            except Exception as e:
                print(f"⚠️ Watcher [{name}] error: {e}")

    # ── Background Services ──

    def _init_background_services(self):
        """Lazy-init background services (AutoDream, SessionMemory, MagicDocs)."""
        if self._services_initialized:
            return
        from memory import Memory
        memory = Memory(self.cfg)
        self._fork_manager = ForkedAgentManager(Agent, self.cfg, self.cwd)
        self._auto_dream = AutoDream(
            self._fork_manager.get("auto-dream"), memory
        )
        self._session_memory = SessionMemory(
            self._fork_manager.get("session-memory"), memory
        )
        self._magic_docs = MagicDocs(
            self._fork_manager.get("magic-docs"), memory
        )
        self._services_initialized = True
        print("   📋 Background services: AutoDream, SessionMemory, MagicDocs")

    def _tick_background_services(self):
        """Run background services on heartbeat."""
        self._init_background_services()

        # 1. AutoDream — memory consolidation
        try:
            msg = self._auto_dream.tick()
            if msg:
                print(f"   {msg}")
        except Exception as e:
            print(f"   ⚠️ AutoDream: {e}")

        # 2. Magic Docs — self-updating documentation
        try:
            msg = self._magic_docs.tick()
            if msg:
                print(f"   {msg}")
        except Exception as e:
            print(f"   ⚠️ MagicDocs: {e}")

    # ── IPC Task Handling ──

    def _init_agent_lazy(self):
        """Initialize agent on first task."""
        if self.agent is None:
            api_key = self.cfg.get_api_key()
            if not api_key:
                # Try .uta/env file
                env_file = Path.home() / ".uta" / "env"
                if env_file.exists():
                    for line in env_file.read_text().splitlines():
                        line = line.strip()
                        if line.startswith("DEEPSEEK_API_KEY="):
                            key = line.split("=", 1)[1].strip()
                            if key:
                                api_key = key
                                os.environ["DEEPSEEK_API_KEY"] = key
                                break
            if not api_key:
                # Try Hermes config fallback
                key = self._get_key_from_hermes()
                if key:
                    api_key = key
                    os.environ["DEEPSEEK_API_KEY"] = key
            self.agent = Agent(cwd=self.cwd, mode="allow", cfg=self.cfg)
            return True
        return False

    def _get_key_from_hermes(self) -> str | None:
        """Extract API key from Hermes config as fallback."""
        try:
            hermes_cfg = Path.home() / ".hermes" / "config.yaml"
            content = hermes_cfg.read_text()
            in_deepseek = False
            for line in content.split('\n'):
                if 'name: deepseek' in line:
                    in_deepseek = True
                    continue
                if in_deepseek and 'api_key:' in line:
                    return line.split(':', 1)[1].strip()
            return None
        except Exception:
            return None

    def _handle_ipc_task(self, task_str: str, async_mode: bool = False, poll_mode: bool = False):
        """Handle an incoming task from IPC."""
        if poll_mode:
            return self._async_results.get(task_str)

        self._init_agent_lazy()
        self.task_count += 1
        self.last_task_time = datetime.now()

        task_id = str(uuid.uuid4())[:8]

        if async_mode:
            # Run in background thread
            def run_async():
                try:
                    result = self.agent.run(task_str)
                    self._async_results[task_id] = result
                except Exception as e:
                    self._async_results[task_id] = f"Error: {e}"
            thread = threading.Thread(target=run_async, daemon=True)
            thread.start()
            return task_id

        # Synchronous task
        try:
            result = self.agent.run(task_str)
            return result
        except Exception as e:
            return f"Error: {e}"

    # ── Status ──

    def _get_status(self) -> dict:
        status = {
            "running": self.running,
            "pid": os.getpid(),
            "uptime": self._uptime(),
            "task_count": self.task_count,
            "last_task": self.last_task_time.isoformat() if self.last_task_time else None,
            "cwd": str(self.cwd),
            "model": self.agent.model if self.agent else "not initialized",
            "idle_minutes": self._idle_minutes(),
        }
        # Add background service status if initialized
        if self._services_initialized:
            services = {}
            if self._auto_dream:
                gates = self._auto_dream.gate_status()
                services["auto_dream"] = {
                    "enabled": True,
                    "last_consolidated": self._auto_dream._state.get("last_consolidated"),
                    "session_count": gates.get("session_count", 0),
                    "gates_ready": gates.get("time_gate", False) and gates.get("sessions_gate", False),
                }
            if self._magic_docs:
                services["magic_docs"] = {
                    "enabled": True,
                    "registered_count": len(self._magic_docs.list_registered()),
                }
            status["services"] = services
        return status
        return status

    def _uptime(self) -> str:
        if not self.start_time:
            return "0s"
        delta = datetime.now() - self.start_time
        h, r = divmod(int(delta.total_seconds()), 3600)
        m, s = divmod(r, 60)
        return f"{h}h {m}m {s}s"

    def _idle_minutes(self) -> float:
        if not self.last_task_time:
            return 0.0
        return (datetime.now() - self.last_task_time).total_seconds() / 60

    def _write_status(self):
        """Write status to JSON file for external inspection."""
        try:
            status = self._get_status()
            STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
            STATUS_PATH.write_text(json.dumps(status, indent=2))
        except Exception:
            pass

    def _cleanup(self):
        """Clean up on shutdown."""
        try:
            if STATUS_PATH.exists():
                STATUS_PATH.unlink()
        except Exception:
            pass

    # ── Notifications ──

    def _notify(self, message: str):
        """Send a notification. Placeholder for Telegram/webhook integration."""
        print(f"🔔 {message}")


# ── CLI helpers ──

def start_daemon(cwd: Path | None = None):
    """Entry point for uta --daemon."""
    daemon = Daemon(cwd=cwd)
    daemon.start()


def send_task(task: str, timeout: int = 300) -> str:
    """Send a task to the running daemon."""
    from ipc import DaemonClient
    client = DaemonClient()
    if not client.is_running():
        return "❌ Daemon is not running. Start it with: uta --daemon"
    result = client.send(task, timeout=timeout)
    return result.get("content", "No response")


def daemon_status() -> str:
    """Get daemon status as a human-readable string."""
    from ipc import DaemonClient
    client = DaemonClient()
    if not client.is_running():
        return "❌ Daemon is not running"
    status = client.get_status()
    parts = [
        f"✅ Daemon running (PID: {status.get('pid', '?')})",
        f"   Uptime: {status.get('uptime', '?')}",
        f"   Tasks completed: {status.get('task_count', 0)}",
        f"   Model: {status.get('model', '?')}",
        f"   Working dir: {status.get('cwd', '?')}",
    ]
    last = status.get("last_task")
    if last:
        parts.append(f"   Last task: {last}")
    idle = status.get("idle_minutes", 0)
    if idle:
        parts.append(f"   Idle: {idle:.0f}m")
    return "\n".join(parts)


def stop_daemon() -> str:
    """Stop the running daemon."""
    from ipc import DaemonClient
    client = DaemonClient()
    if not client.is_running():
        return "❌ Daemon is not running"
    result = client.shutdown()
    return "🛑 Daemon stopped"
