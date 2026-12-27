"""Uta — Bridge to hayula-siyaq token compression and bullet memory.

Discovers the sibling or installed `hayula-siyaq` package dynamically (with a
safe built-in fallback when running standalone) and applies context-aware token
compression inside Uta's agent loop without corrupting exact source code reads.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import re
from pathlib import Path
from typing import Any

UTA_DIR = Path(__file__).resolve().parent

# Tools whose exact characters/indentation/line-numbers must never be altered
EXACT_TOOLS = frozenset({"read", "write", "edit"})

# Tools where line breaks carry structural meaning (code, diffs, logs, grep hits)
LINE_PRESERVING_TOOLS = frozenset({
    "bash", "grep", "glob", "git_status", "git_diff", "git_log",
    "lsp_diagnostics", "hayula_run",
})

# Patterns from hayula-siyaq that flatten newlines or strip angle-bracket tokens
# (safe for web/HTML prose & compacted summaries, skipped for CLI/code output).
_NEWLINE_FLATTEN_PATTERNS = frozenset({r"\s+", r"<[^>]+>", r"^ .*\n(?=^.)"})


def _candidate_siyaq_dirs(cwd: Path | None = None) -> list[Path]:
    out: list[Path] = []
    env_p = os.environ.get("HAYULA_SIYAQ_PATH")
    if env_p:
        out.append(Path(env_p).expanduser())
    out.append(UTA_DIR.parent / "hayula-siyaq")
    if cwd is not None:
        out.append(Path(cwd).resolve().parent / "hayula-siyaq")
    stack_home = Path(os.environ.get("HAYULA_STACK_HOME", str(Path.home() / ".hayula-stack")))
    out.append(stack_home / "hayula-siyaq")
    out.append(Path.home() / "hayula-siyaq")
    seen: set[Path] = set()
    uniq: list[Path] = []
    for p in out:
        rp = p.resolve() if p.exists() else p
        if rp not in seen:
            seen.add(rp)
            uniq.append(rp)
    return uniq


def _load_siyaq_classes(cwd: Path | None = None) -> tuple[Any, Any, str]:
    """Return (CompressCls, RememberCls, backend_label)."""
    # 1. Try installed `siyaq` package
    try:
        mod = importlib.import_module("siyaq")
        if hasattr(mod, "Compress") and hasattr(mod, "Remember"):
            return mod.Compress, mod.Remember, "hayula-siyaq (installed)"
    except Exception:
        pass

    # 2. Try loading compress.py & remember.py directly from hayula-siyaq directory
    for d in _candidate_siyaq_dirs(cwd):
        comp_path = d / "compress.py"
        rem_path = d / "remember.py"
        if comp_path.is_file():
            try:
                c_spec = importlib.util.spec_from_file_location("_hayula_siyaq_compress", str(comp_path))
                if c_spec and c_spec.loader:
                    c_mod = importlib.util.module_from_spec(c_spec)
                    c_spec.loader.exec_module(c_mod)
                    comp_cls = getattr(c_mod, "Compress", None)
                else:
                    comp_cls = None

                rem_cls = None
                if rem_path.is_file():
                    r_spec = importlib.util.spec_from_file_location("_hayula_siyaq_remember", str(rem_path))
                    if r_spec and r_spec.loader:
                        r_mod = importlib.util.module_from_spec(r_spec)
                        r_spec.loader.exec_module(r_mod)
                        rem_cls = getattr(r_mod, "Remember", None)

                if comp_cls is not None:
                    return comp_cls, rem_cls, f"hayula-siyaq ({d})"
            except Exception:
                continue

    return None, None, "builtin-fallback"


class _FallbackCompress:
    """Minimal fallback compressor used only when hayula-siyaq is absent."""

    def __init__(self):
        self.patterns = [
            (r"\x1b\[[0-9;]*[a-zA-Z]", "", "Remove ANSI codes"),
            (r"[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏]", "", "Remove spinner chars"),
            (r"[ \t]+$", "", "Trim trailing whitespace"),
            (r"\n{3,}", "\n\n", "Collapse blank lines"),
            (r" {2,}", " ", "Collapse repeated spaces"),
            (r"[a-f0-9]{40}", "[sha]", "Collapse SHA hashes"),
            (r"[a-f0-9]{32}", "[hash]", "Collapse long hashes"),
            (r"([a-f0-9]{12})[a-f0-9]{52}", r"\1", "Shorten container IDs"),
        ]
        self.patterns_loaded = len(self.patterns)

    def compress(self, text: str) -> dict[str, Any]:
        if not text:
            return {"original_size": 0, "compressed_size": 0, "ratio": 0.0, "text": "", "patterns_applied": 0}
        out = text
        applied = 0
        for pat, rep, _ in self.patterns:
            new_out = re.sub(pat, rep, out, flags=re.MULTILINE)
            if new_out != out:
                applied += 1
            out = new_out
        orig = len(text)
        comp = len(out)
        ratio = round((1 - comp / orig) * 100, 1) if orig else 0.0
        return {
            "original_size": orig,
            "compressed_size": comp,
            "ratio": ratio,
            "text": out,
            "patterns_applied": applied,
        }


class SiyaqBridge:
    """Context-aware Siyaq compression + optional bullet memory for Uta's agent loop."""

    def __init__(self, cwd: Path | None = None, enabled: bool = True, min_chars: int = 600):
        self.cwd = Path(cwd) if cwd else UTA_DIR
        self.enabled = bool(enabled)
        self.min_chars = max(100, int(min_chars))
        comp_cls, rem_cls, backend = _load_siyaq_classes(self.cwd)
        self.backend = backend
        self._compressor = comp_cls() if comp_cls is not None else _FallbackCompress()
        self._remember_cls = rem_cls
        self._remember_inst = None

        # Session telemetry
        self.calls = 0
        self.original_chars = 0
        self.compressed_chars = 0
        self.patterns_loaded = int(getattr(self._compressor, "patterns_loaded", len(getattr(self._compressor, "patterns", []))))

    @property
    def chars_saved(self) -> int:
        return max(0, self.original_chars - self.compressed_chars)

    @property
    def est_tokens_saved(self) -> int:
        return self.chars_saved // 4

    @property
    def ratio_pct(self) -> float:
        if self.original_chars <= 0:
            return 0.0
        return round((self.chars_saved / self.original_chars) * 100, 1)

    def _run_patterns(self, text: str, *, preserve_newlines: bool) -> dict[str, Any]:
        if not text:
            return {"original_size": 0, "compressed_size": 0, "ratio": 0.0, "text": "", "patterns_applied": 0}
        if not preserve_newlines:
            return self._compressor.compress(text)

        patterns = getattr(self._compressor, "patterns", None)
        if not patterns:
            return self._compressor.compress(text)

        orig = len(text)
        out = text
        applied = 0
        for pat, rep, _name in patterns:
            if pat in _NEWLINE_FLATTEN_PATTERNS:
                continue
            try:
                flags = re.MULTILINE if isinstance(pat, str) and ("^" in pat or r"\n" in pat or "$" in pat) else 0
                new_out = re.sub(pat, rep, out, flags=flags)
                if new_out != out:
                    applied += 1
                out = new_out
            except Exception:
                continue
        # Normalize horizontal whitespace per line while keeping newlines intact
        lines = [re.sub(r"[ \t]{2,}", " ", ln).rstrip() for ln in out.splitlines()]
        out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
        comp = len(out)
        ratio = round((1 - comp / orig) * 100, 1) if orig else 0.0
        return {
            "original_size": orig,
            "compressed_size": comp,
            "ratio": ratio,
            "text": out,
            "patterns_applied": applied,
        }

    def compress_text(self, text: str, *, preserve_newlines: bool = True, force: bool = False) -> str:
        """Compress arbitrary text and record savings if compression shrinks it."""
        if not text or (not self.enabled and not force):
            return text
        if not force and len(text) < self.min_chars:
            return text
        res = self._run_patterns(text, preserve_newlines=preserve_newlines)
        compressed = res.get("text", text)
        if len(compressed) < len(text):
            self.calls += 1
            self.original_chars += len(text)
            self.compressed_chars += len(compressed)
            return compressed
        return text

    def compress_tool_output(self, tool_name: str, output: str) -> str:
        """Compress verbose tool output safely while keeping code reads untouched."""
        if not self.enabled or not output or len(output) < self.min_chars:
            return output
        t = (tool_name or "").strip().lower()
        if t in EXACT_TOOLS:
            return output
        # Preserve line structure for CLI/diff/grep/code tools; full prose compression for web/search/research
        preserve_nl = t in LINE_PRESERVING_TOOLS or t.startswith("git_") or t.startswith("mcp_")
        return self.compress_text(output, preserve_newlines=preserve_nl)

    def compress_history_messages(self, messages: list[dict[str, Any]], keep_recent: int = 6) -> int:
        """Compress older tool results in-place before hard compaction. Returns chars saved."""
        if not self.enabled or len(messages) <= keep_recent + 2:
            return 0
        saved = 0
        cutoff = max(2, len(messages) - keep_recent)
        for idx in range(2, cutoff):
            msg = messages[idx]
            content = msg.get("content")
            if not isinstance(content, str) or len(content) < self.min_chars:
                continue
            role = msg.get("role")
            if role == "tool" or (role == "user" and "<tool_" in content):
                new_c = self.compress_text(content, preserve_newlines=True)
                if len(new_c) < len(content):
                    saved += len(content) - len(new_c)
                    msg["content"] = new_c
        return saved

    def remember(self, db_path: str | None = None):
        """Lazily initialize hayula-siyaq's SQLite bullet memory if available."""
        if self._remember_inst is not None:
            return self._remember_inst
        if self._remember_cls is None:
            return None
        path = db_path or str(Path(os.environ.get("UTA_HOME", str(Path.home() / ".uta"))) / "siyaq_memory.db")
        self._remember_inst = self._remember_cls({"memory_db": path})
        return self._remember_inst

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "backend": self.backend,
            "patterns": self.patterns_loaded,
            "min_chars": self.min_chars,
            "compressions": self.calls,
            "original_chars": self.original_chars,
            "compressed_chars": self.compressed_chars,
            "chars_saved": self.chars_saved,
            "est_tokens_saved": self.est_tokens_saved,
            "ratio_pct": self.ratio_pct,
            "remember_available": self._remember_cls is not None,
        }

    def summary(self) -> str:
        st = self.status()
        state = "ON" if st["enabled"] else "OFF"
        return (
            f"Siyaq Compression: {state} ({st['backend']}, {st['patterns']} patterns) | "
            f"Calls: {st['compressions']} | Saved: {st['chars_saved']:,} chars "
            f"(~{st['est_tokens_saved']:,} tokens, {st['ratio_pct']}%)"
        )
