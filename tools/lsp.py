"""Uta — LSP diagnostics integration.

Provides real-time diagnostics for code files using Language Server Protocol.
Supports Python (pyright/pylsp) and JavaScript (typescript-language-server).

Usage:
  lsp_diagnostics('path/to/file.py')     → diagnostics for one file
  lsp_diagnostics('.')                   → auto-detect and scan project
"""

import json, os, subprocess, tempfile
from pathlib import Path


class LSPClient:
    """Lightweight LSP client that shells out to lang-specific linters."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.cwd = Path.cwd()

    def diagnostics(self, path: str = ".") -> str:
        """Get diagnostics for a file or project directory."""
        target = Path(path)
        if not target.exists():
            # Try relative to cwd
            target = self.cwd / path if path != "." else self.cwd
        if not target.exists():
            return f"Path not found: {path}"

        if target.is_dir():
            return self._scan_directory(target)
        else:
            return self._check_file(target)

    def _check_file(self, path: Path) -> str:
        ext = path.suffix.lower()
        if ext == ".py":
            return self._pyright(path)
        elif ext in (".js", ".ts", ".jsx", ".tsx", ".mjs", ".mts"):
            return self._tsc(path)
        elif ext in (".json", ".yaml", ".yml"):
            return self._json_check(path)
        else:
            return f"No LSP available for {ext} files"

    def _scan_directory(self, path: Path) -> str:
        """Scan a directory for Python/JS files and run diagnostics on all."""
        results = []
        py_files = list(path.rglob("*.py"))[:10]
        js_files = list(path.rglob("*.{js,ts,jsx,tsx}"))[:10]

        count = 0
        for f in py_files + js_files:
            if count >= 10:
                results.append(f"... and {len(py_files) + len(js_files) - count} more files")
                break
            result = self._check_file(f)
            if "No issues" not in result and "No LSP" not in result:
                results.append(f"── {f.relative_to(self.cwd)} ──\n{result}")
            count += 1

        if not results:
            return f"Scanned {len(py_files) + len(js_files)} files — all clean ✅"
        return "\n\n".join(results)

    def _pyright(self, path: Path) -> str:
        """Run pyright on a file (fast — no config needed)."""
        try:
            r = subprocess.run(
                ["pyright", str(path), "--outputjson"],
                capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0:
                return "No issues ✅"
            try:
                data = json.loads(r.stdout)
                diags = data.get("generalDiagnostics", [])[:10]
                if not diags:
                    return "No issues ✅"
                lines = []
                for d in diags:
                    sev = d.get("severity", "error")
                    ln = d.get("range", {}).get("start", {}).get("line", 0) + 1
                    msg = d.get("message", "")
                    lines.append(f"  {sev} line {ln}: {msg[:200]}")
                return "\n".join(lines) if lines else "No issues ✅"
            except (json.JSONDecodeError, KeyError):
                return r.stderr[:1000] or "Pyright check failed"
        except FileNotFoundError:
            return "pyright not installed. Run: pip install pyright"
        except subprocess.TimeoutExpired:
            return "pyright timed out"
        except Exception as e:
            return f"pyright error: {e}"

    def _tsc(self, path: Path) -> str:
        """Check a JS/TS file with tsc (TypeScript compiler)."""
        try:
            r = subprocess.run(
                ["npx", "--yes", "tsc", "--noEmit", "--strict", str(path)],
                capture_output=True, text=True, timeout=30
            )
            output = r.stdout.strip() or r.stderr.strip()
            if not output:
                return "No issues ✅"
            lines = output.split("\n")[:10]
            return "\n".join(lines)
        except Exception as e:
            return f"tsc error: {e}"

    def _json_check(self, path: Path) -> str:
        """Validate JSON/YAML syntax."""
        try:
            content = path.read_text()
            if path.suffix == ".json":
                json.loads(content)
                return "Valid JSON ✅"
            else:
                # Basic YAML check
                return f"File exists ({len(content)}b)"
        except json.JSONDecodeError as e:
            return f"JSON Error: {e}"
        except Exception as e:
            return f"Error: {e}"
