"""Uta — Unix socket IPC for daemon communication.

Allows external processes (CLI, Telegram bot, web UI) to send tasks
to a running Uta daemon and receive responses.
"""

import json, os, socket, struct, time
from pathlib import Path

IPC_DIR = Path.home() / ".uta" / "daemon"
SOCKET_PATH = IPC_DIR / "socket"
STATUS_PATH = IPC_DIR / "status.json"
MAX_MSG_SIZE = 100 * 1024 * 1024  # 100MB


def _ensure_dir():
    IPC_DIR.mkdir(parents=True, exist_ok=True)


def _send_msg(conn, msg: dict):
    """Send a JSON message over a socket connection with length prefix."""
    data = json.dumps(msg).encode("utf-8")
    conn.sendall(struct.pack("!I", len(data)))
    conn.sendall(data)


def _recv_msg(conn) -> dict:
    """Receive a length-prefixed JSON message from a socket."""
    raw_len = conn.recv(4)
    if not raw_len:
        return {}
    msg_len = struct.unpack("!I", raw_len)[0]
    if msg_len > MAX_MSG_SIZE:
        raise ValueError(f"Message too large: {msg_len}")
    data = b""
    while len(data) < msg_len:
        chunk = conn.recv(min(65536, msg_len - len(data)))
        if not chunk:
            break
        data += chunk
    return json.loads(data.decode("utf-8"))


class DaemonClient:
    """Client for communicating with a running Uta daemon."""

    def __init__(self, socket_path: Path | None = None):
        self.socket_path = socket_path or SOCKET_PATH

    def is_running(self) -> bool:
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(2)
            s.connect(str(self.socket_path))
            s.close()
            return True
        except (FileNotFoundError, ConnectionRefusedError, OSError):
            return False

    def send(self, task: str, timeout: int = 300) -> dict:
        """Send a task to the daemon and wait for response."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(str(self.socket_path))
        try:
            _send_msg(s, {"type": "task", "content": task})
            result = _recv_msg(s)
            return result
        finally:
            s.close()

    def send_async(self, task: str) -> dict:
        """Send a task and return immediately with a task_id."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect(str(self.socket_path))
        try:
            _send_msg(s, {"type": "task_async", "content": task})
            result = _recv_msg(s)
            return result
        finally:
            s.close()

    def get_status(self) -> dict:
        """Get daemon status (tasks running, uptime, etc.)."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect(str(self.socket_path))
        try:
            _send_msg(s, {"type": "status"})
            result = _recv_msg(s)
            return result
        finally:
            s.close()

    def shutdown(self) -> dict:
        """Request the daemon to shut down gracefully."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(10)
        s.connect(str(self.socket_path))
        try:
            _send_msg(s, {"type": "shutdown"})
            result = _recv_msg(s)
            return result
        finally:
            s.close()

    def get_task_result(self, task_id: str) -> dict | None:
        """Poll for a completed async task result."""
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(5)
            s.connect(str(self.socket_path))
            _send_msg(s, {"type": "task_result", "task_id": task_id})
            return _recv_msg(s)
        except Exception:
            return None


class DaemonServer:
    """Unix socket server that the daemon runs to accept IPC connections."""

    def __init__(self, task_handler, status_handler=None):
        self.socket_path = SOCKET_PATH
        self.task_handler = task_handler  # callable(task_str) -> response_str
        self.status_handler = status_handler or (lambda: {"status": "ok"})
        self._server = None
        self.running = False

    def start(self):
        _ensure_dir()
        # Remove stale socket
        if self.socket_path.exists():
            self.socket_path.unlink()
        self._server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._server.bind(str(self.socket_path))
        self._server.listen(10)
        self._server.settimeout(1.0)  # Allow periodic checks
        self.socket_path.chmod(0o600)
        self.running = True

    def stop(self):
        self.running = False
        if self._server:
            try:
                self._server.close()
            except Exception:
                pass
        if self.socket_path.exists():
            self.socket_path.unlink()

    def accept_one(self, timeout: float = 1.0) -> bool:
        """Accept and handle one connection. Returns True if handled."""
        try:
            conn, addr = self._server.accept()
        except socket.timeout:
            return False
        except OSError:
            return False

        try:
            conn.settimeout(30)
            msg = _recv_msg(conn)
            msg_type = msg.get("type", "")

            if msg_type == "task":
                task = msg.get("content", "")
                result = self.task_handler(task)
                _send_msg(conn, {"type": "result", "content": result, "success": True})

            elif msg_type == "task_async":
                task = msg.get("content", "")
                task_id = self.task_handler(task, async_mode=True)
                _send_msg(conn, {"type": "accepted", "task_id": task_id})

            elif msg_type == "task_result":
                task_id = msg.get("task_id", "")
                result = self.task_handler(task_id, poll_mode=True)
                _send_msg(conn, result or {"type": "result", "content": "not_found"})

            elif msg_type == "status":
                status = self.status_handler() if self.status_handler else {}
                _send_msg(conn, {"type": "status", **status})

            elif msg_type == "shutdown":
                _send_msg(conn, {"type": "shutdown", "content": "goodbye"})
                conn.close()
                self.running = False
                return True

            else:
                _send_msg(conn, {"type": "error", "content": f"Unknown type: {msg_type}"})

        except Exception as e:
            try:
                _send_msg(conn, {"type": "error", "content": str(e)})
            except Exception:
                pass
        finally:
            conn.close()

        return True
