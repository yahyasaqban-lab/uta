"""Uta — File watcher with proactive triggers.

Monitors files/directories for changes and triggers actions.
Uses polling (cross-platform) with optional inotify on Linux.

Watch types:
- file_modified: triggers when a file changes
- file_created: triggers when a new file appears
- file_deleted: triggers when a file is removed
- pattern_match: triggers when a file matches a regex
"""

import os, re, time, fnmatch
from pathlib import Path
from datetime import datetime
from typing import Callable

WATCHERS_PATH = Path.home() / ".uta" / "watchers.json"


class FileWatcher:
    """Monitors a file or directory for changes."""

    def __init__(self, name: str, path: str, pattern: str = "*",
                 watch_type: str = "file_modified", recursive: bool = False,
                 action: str = "", cooldown: int = 10):
        self.name = name
        self.path = Path(path).expanduser().resolve()
        self.pattern = pattern
        self.watch_type = watch_type
        self.recursive = recursive
        self.action = action  # Shell command or agent prompt to run
        self.cooldown = cooldown  # Min seconds between triggers
        self._last_trigger: float = 0
        self._snapshots: dict[str, float] = {}  # path -> mtime

    def check(self) -> str | None:
        """Check if any watched files changed. Returns action to run or None."""
        now = time.time()
        if now - self._last_trigger < self.cooldown:
            return None

        if self.path.is_file():
            return self._check_file(self.path)
        elif self.path.is_dir():
            return self._check_directory()
        return None

    def _check_file(self, fp: Path) -> str | None:
        if not fp.exists():
            if self.watch_type == "file_deleted":
                self._last_trigger = time.time()
                return self.action
            return None

        current_mtime = fp.stat().st_mtime
        last_mtime = self._snapshots.get(str(fp))

        if last_mtime is None:
            self._snapshots[str(fp)] = current_mtime
            if self.watch_type == "file_created":
                self._last_trigger = time.time()
                return self.action
            return None

        if current_mtime != last_mtime:
            self._snapshots[str(fp)] = current_mtime
            if self.watch_type == "file_modified":
                self._last_trigger = time.time()
                return self._action_with_path(fp)
            return None

        return None

    def _check_directory(self) -> str | None:
        files = []
        if self.recursive:
            files = list(self.path.rglob(self.pattern))
        else:
            files = list(self.path.glob(self.pattern))

        current: dict[str, float] = {}
        for fp in files:
            if fp.is_file():
                current[str(fp)] = fp.stat().st_mtime

        # Check for new files
        for fp_str, mtime in current.items():
            if fp_str not in self._snapshots:
                self._snapshots = current
                if self.watch_type in ("file_created", "file_modified"):
                    self._last_trigger = time.time()
                    return self._action_with_path(Path(fp_str))

        # Check for modified files
        for fp_str, mtime in current.items():
            if fp_str in self._snapshots and self._snapshots[fp_str] != mtime:
                self._snapshots[fp_str] = mtime
                if self.watch_type == "file_modified":
                    self._last_trigger = time.time()
                    return self._action_with_path(Path(fp_str))

        # Check for deleted files
        for fp_str in list(self._snapshots.keys()):
            if fp_str not in current:
                del self._snapshots[fp_str]
                if self.watch_type == "file_deleted":
                    self._last_trigger = time.time()
                    return self._action_with_path(Path(fp_str))

        self._snapshots = current
        return None

    def _action_with_path(self, fp: Path) -> str:
        """Replace {path} in action with matched file path."""
        if self.action and "{path}" in self.action:
            return self.action.replace("{path}", str(fp))
        return self.action

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "path": str(self.path),
            "pattern": self.pattern,
            "watch_type": self.watch_type,
            "recursive": self.recursive,
            "action": self.action,
            "cooldown": self.cooldown,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FileWatcher":
        return cls(
            name=data["name"],
            path=data["path"],
            pattern=data.get("pattern", "*"),
            watch_type=data.get("watch_type", "file_modified"),
            recursive=data.get("recursive", False),
            action=data.get("action", ""),
            cooldown=data.get("cooldown", 10),
        )


class WatcherManager:
    """Manages multiple file watchers with persistence."""

    def __init__(self):
        self._watchers: dict[str, FileWatcher] = {}
        self._load()

    def _load(self):
        if WATCHERS_PATH.exists():
            try:
                import json
                data = json.loads(WATCHERS_PATH.read_text())
                for d in data:
                    w = FileWatcher.from_dict(d)
                    self._watchers[w.name] = w
            except Exception:
                pass

    def _save(self):
        import json
        data = [w.to_dict() for w in self._watchers.values()]
        WATCHERS_PATH.parent.mkdir(parents=True, exist_ok=True)
        WATCHERS_PATH.write_text(json.dumps(data, indent=2))

    def add(self, name: str, path: str, pattern: str = "*",
            watch_type: str = "file_modified", recursive: bool = False,
            action: str = "", cooldown: int = 10) -> str:
        if name in self._watchers:
            return f"Watcher '{name}' already exists"
        w = FileWatcher(name, path, pattern, watch_type, recursive, action, cooldown)
        self._watchers[name] = w
        self._save()
        return f"✅ Watcher '{name}' added ({watch_type}: {path}/{pattern})"

    def remove(self, name: str) -> str:
        if name not in self._watchers:
            return f"Watcher '{name}' not found"
        del self._watchers[name]
        self._save()
        return f"Removed watcher '{name}'"

    def list_watchers(self) -> list[dict]:
        return [w.to_dict() for w in self._watchers.values()]

    def check_all(self) -> list[tuple[str, str]]:
        """Check all watchers. Returns list of (name, action) for triggered ones."""
        triggered = []
        for name, w in self._watchers.items():
            result = w.check()
            if result:
                triggered.append((name, result))
        return triggered

    def get(self, name: str) -> FileWatcher | None:
        return self._watchers.get(name)
