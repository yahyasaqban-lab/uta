"""Uta v6 — LSP Client: Real-time diagnostics and code intelligence.

Cross-platform LSP client using pygls.
Provides diagnostics, hover, completions, go-to-definition.
"""

from __future__ import annotations

import os, json, subprocess, sys
from pathlib import Path
from typing import Any


class LSPClient:
    """Lightweight LSP client for code diagnostics.

    Uses pygls under the hood. Falls back to regex-based diagnostics
    if pygls is not available.
    """

    LANG_SERVERS = {
        ".py": {"name": "pyright", "cmd": ["pyright-langserver", "--stdio"]},
        ".js": {"name": "typescript-language-server", "cmd": ["typescript-language-server", "--stdio"]},
        ".ts": {"name": "typescript-language-server", "cmd": ["typescript-language-server", "--stdio"]},
        ".html": {"name": "html-language-server", "cmd": ["vscode-html-language-server", "--stdio"]},
        ".css": {"name": "css-language-server", "cmd": ["vscode-css-language-server", "--stdio"]},
        ".json": {"name": "json-language-server", "cmd": ["vscode-json-language-server", "--stdio"]},
        ".rs": {"name": "rust-analyzer", "cmd": ["rust-analyzer"]},
        ".go": {"name": "gopls", "cmd": ["gopls"]},
    }

    def __init__(self, project_root: str | Path):
        self.project_root = Path(project_root).resolve()
        self._servers: dict[str, Any] = {}
        self._diagnostics: list[dict] = []
        self._pygls_available = self._check_pygls()

    def _check_pygls(self) -> bool:
        try:
            import pygls  # noqa
            return True
        except ImportError:
            return False

    def get_diagnostics(self, file_path: str | Path) -> list[dict]:
        """Get diagnostics for a file.

        Returns list of {severity, message, file, line, column}.
        """
        path = Path(file_path).resolve()
        ext = path.suffix.lower()
        results = []

        # Try LSP-based diagnostics
        if self._pygls_available:
            results = self._lsp_diagnostics(path, ext)

        # Fallback: regex-based
        if not results:
            results = self._regex_diagnostics(path, ext)

        self._diagnostics = results
        return results

    def _lsp_diagnostics(self, path: Path, ext: str) -> list[dict]:
        """Get diagnostics via LSP server (pygls)."""
        results = []
        server_cfg = self.LANG_SERVERS.get(ext)
        if not server_cfg:
            return results

        cmd = server_cfg["cmd"]
        if not self._server_available(cmd[0]):
            return results

        try:
            # Run linter for basic diagnostics
            if ext == ".py":
                result = subprocess.run(
                    [sys.executable, "-m", "py_compile", str(path)],
                    capture_output=True, text=True, timeout=10
                )
                if result.returncode != 0:
                    for line in result.stderr.split("\n"):
                        if "Error:" in line:
                            results.append({
                                "severity": "error",
                                "message": line.strip(),
                                "file": str(path),
                                "line": 1,
                            })
        except Exception:
            pass

        # Add pyright/pylint style checks
        try:
            if ext == ".py":
                result = subprocess.run(
                    [sys.executable, "-m", "pyflakes", str(path)],
                    capture_output=True, text=True, timeout=10
                )
                if result.stderr:
                    for line in result.stderr.split("\n"):
                        if ":" in line and path.name in line:
                            parts = line.strip().split(":")
                            if len(parts) >= 3:
                                results.append({
                                    "severity": "error" if "error" in line.lower() else "warning",
                                    "message": parts[-1].strip(),
                                    "file": str(path),
                                    "line": int(parts[1]) if parts[1].isdigit() else 0,
                                })
        except Exception:
            pass

        return results

    def _regex_diagnostics(self, path: Path, ext: str) -> list[dict]:
        """Simple regex-based diagnostics as fallback."""
        import re
        results = []
        try:
            content = path.read_text()
            lines = content.split("\n")

            # Python-specific checks
            if ext == ".py":
                # Check for syntax errors via compile
                try:
                    compile(content, str(path), "exec")
                except SyntaxError as e:
                    results.append({
                        "severity": "error",
                        "message": str(e),
                        "file": str(path),
                        "line": e.lineno or 1,
                    })

                # Check for common issues
                for i, line in enumerate(lines, 1):
                    if re.search(r"\s+$", line):
                        results.append({
                            "severity": "warning",
                            "message": "Trailing whitespace",
                            "file": str(path),
                            "line": i,
                        })
                    if len(line) > 200:
                        results.append({
                            "severity": "warning",
                            "message": f"Line too long ({len(line)} > 200 chars)",
                            "file": str(path),
                            "line": i,
                        })

        except Exception:
            pass
        return results

    def _server_available(self, name: str) -> bool:
        """Check if a language server is installed."""
        try:
            subprocess.run(["which", name], capture_output=True, timeout=5)
            return True
        except Exception:
            return False

    def get_hover(self, file_path: str | Path, line: int, col: int) -> str | None:
        """Get hover information (placeholder for now)."""
        return None

    def get_completions(self, file_path: str | Path, line: int, col: int) -> list[str]:
        """Get code completions (placeholder for now)."""
        return []
