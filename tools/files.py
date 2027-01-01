"""Uta — File tools: read/write/edit/grep/glob + file history snapshots"""

import difflib, json, os, re, subprocess
from pathlib import Path


class FileHistory:
    """Snapshot-based file history. Auto-saves before every write/edit."""

    def __init__(self, cwd: Path, cfg):
        self.cwd = cwd
        self.enabled = cfg.get("file_history", True)
        self.max_snapshots = cfg.get("file_history_max", 50)
        try:
            from config import UTA_DIR
            self._history_dir = UTA_DIR / "file_history"
        except Exception:
            self._history_dir = Path.home() / ".uta" / "file_history"
        if self.enabled:
            try:
                self._history_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                self.enabled = False

    def snapshot(self, path: Path):
        """Save a snapshot of a file before modification."""
        if not self.enabled or not path.exists():
            return
        rel = self._safe_rel(path)
        dest = self._history_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Rotate old snapshots
        snapshots = sorted(dest.parent.glob(f"{dest.name}.*"), key=lambda p: p.stat().st_mtime)
        while len(snapshots) >= self.max_snapshots:
            snapshots[0].unlink()
            snapshots = snapshots[1:]
        # Write new snapshot with timestamp
        ts = int(path.stat().st_mtime)
        snap = dest.parent / f"{dest.name}.{ts}"
        try:
            snap.write_bytes(path.read_bytes())
        except Exception:
            pass

    def _safe_rel(self, p: Path) -> Path:
        try:
            return p.relative_to(self.cwd)
        except ValueError:
            return p


SECRET_PATTERNS = [
    (r'(?i)(api[_-]?key\s*[:=]\s*)[^\s,;\'"]+', r'\1[REDACTED]'),
    (r'(?i)(api[_-]?secret\s*[:=]\s*)[^\s,;\'"]+', r'\1[REDACTED]'),
    (r'(?i)(token\s*[:=]\s*)[^\s,;\'"]+', r'\1[REDACTED]'),
    (r'(?i)(password\s*[:=]\s*)[^\s,;\'"]+', r'\1[REDACTED]'),
    (r'(?i)(passwd\s*[:=]\s*)[^\s,;\'"]+', r'\1[REDACTED]'),
    (r'(?i)(secret\s*[:=]\s*)[^\s,;\'"]+', r'\1[REDACTED]'),
    (r'sk-[a-zA-Z0-9]{10,}', '[REDACTED KEY]'),
    (r'ghp_[a-zA-Z0-9]{36,}', '[REDACTED KEY]'),
    (r'-----BEGIN\s+(RSA|EC|DSA|OPENSSH|PGP)\s+PRIVATE KEY-----', '[REDACTED PRIVATE KEY]'),
]


def _redact(content: str) -> str:
    for pat, repl in SECRET_PATTERNS:
        content = re.sub(pat, repl, content)
    return content


def _has_secret(content: str) -> bool:
    for pat, _ in SECRET_PATTERNS:
        if re.search(pat, content):
            return True
    return False


class FileTools:
    def __init__(self, cwd: Path, perm, cfg):
        self.cwd = cwd
        self.perm = perm
        self.history = FileHistory(cwd, cfg)

    def _p(self, p: str) -> Path:
        pt = Path(p).expanduser()
        return pt if pt.is_absolute() else (self.cwd / pt)

    def _rel(self, p: Path) -> str:
        try:
            return str(p.relative_to(self.cwd))
        except ValueError:
            return str(p)

    def read(self, p: str, offset: int = 0, limit: int = 0) -> str:
        """Read a file with optional line offset/limit."""
        fp = self._p(p)
        if not fp.exists():
            return f"NOT FOUND: {p}"
        if fp.name == ".env" or fp.name.startswith(".env"):
            return "[SECURITY BLOCKED: .env file — contents are sensitive]"
        if fp.is_dir():
            items = "\n".join(x.name for x in fp.iterdir())[:1000]
            return f"IS DIR: {p}\n{items}"

        for enc in ('utf-8', 'latin-1', 'cp1252'):
            try:
                content = fp.read_text(encoding=enc)
                break
            except Exception:
                continue
        else:
            return "(binary)"

        redacted = _redact(content)
        has_redactions = redacted != content

        if offset > 0 or limit > 0:
            lines = redacted.splitlines(keepends=True)
            start = offset
            end = (offset + limit) if limit > 0 else len(lines)
            selected = lines[start:end]
            meta = f"(lines {start}-{min(end, len(lines)) - 1} of {len(lines)})"
            prefix = "[REDACTED]\n" if has_redactions else ""
            return f"{meta}\n{prefix}{''.join(selected)}"

        if fp.stat().st_size > 200_000:
            return f"(file too large: {fp.stat().st_size // 1024}KB — use read with offset/limit)"
        prefix = "[REDACTED]\n" if has_redactions else ""
        return prefix + redacted

    def write(self, p: str, content: str) -> str:
        """Write a file (preserving existing on first write). Auto-snapshots history."""
        fp = self._p(p)
        # Scan for secrets
        if _has_secret(content):
            return f"🛡️ BLOCKED: Secret pattern detected in write content for {p}. Remove hardcoded credentials first."
        # Snapshot before overwrite
        if fp.exists():
            self.history.snapshot(fp)
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content)
        return f"Wrote {len(content)}b → {self._rel(fp)}"

    def edit(self, p: str, old: str, new: str) -> str:
        """Edit a file by find-and-replace. Shows diff on success."""
        fp = self._p(p)
        if not fp.exists():
            return f"NOT FOUND: {p}"
        content = fp.read_text(encoding='utf-8', errors='replace')
        if old not in content:
            close = difflib.get_close_matches(old, content.splitlines(), n=3, cutoff=0.6)
            return "Text not found." + ("\nClosest:\n" + "\n".join(close) if close else "")
        # Snapshot before edit
        self.history.snapshot(fp)
        new_content = content.replace(old, new, 1)
        fp.write_text(new_content)
        return f"Edited {self._rel(fp)}"

    def grep(self, pat: str, path: str = ".") -> str:
        """Search files with ripgrep or grep."""
        sp = self._p(path)
        for cmd in [
            ["rg", "-n", "--color=never", pat, str(sp)],
            ["grep", "-rn", "--color=never", pat, str(sp)],
        ]:
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                if r.returncode == 0:
                    out = r.stdout[:3000]
                    return f"{out.count(chr(10))} matches:\n{out}"
                if r.returncode == 1:
                    return "No matches"
            except Exception:
                continue
        return "grep/rg not available"

    def glob(self, pat: str) -> str:
        """Find files by glob pattern."""
        ms = list(self.cwd.glob(pat))
        if not ms:
            return f"No files matching: {pat}"
        lines = [self._rel(m) for m in ms[:60]]
        if len(ms) > 60:
            lines.append(f"... +{len(ms) - 60} more")
        return "\n".join(lines)

    def diff(self, path: str | None = None) -> str:
        """Show diff of uncommitted changes, or diff history for a file."""
        if path:
            return self._file_diff_history(path)
        # Git diff
        try:
            r = subprocess.run(["git", "diff"], capture_output=True, text=True, timeout=10, cwd=self.cwd)
            return r.stdout[:5000] or "No changes"
        except Exception:
            return "git unavailable"

    def _file_diff_history(self, path: str) -> str:
        """Show diff between current file and its last snapshot."""
        fp = self._p(path)
        if not fp.exists():
            return f"NOT FOUND: {path}"
        history_dir = Path.home() / ".uta" / "file_history"
        rel = self._rel(fp)
        snap_dir = history_dir / rel
        snap_parent = snap_dir.parent
        snapshots = sorted(snap_parent.glob(f"{snap_dir.name}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not snapshots:
            return "No history available for this file."
        current = fp.read_text()
        prev = snapshots[0].read_text()
        diff = difflib.unified_diff(
            prev.splitlines(keepends=True),
            current.splitlines(keepends=True),
            fromfile=f"{rel} (previous)",
            tofile=f"{rel} (current)",
        )
        return "".join(diff)[:3000] or "(identical)"
