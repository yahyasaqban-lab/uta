"""
Uta v7 — Quick Fix Engine

Parse LSP diagnostics and generate automated fixes
for common code issues.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Optional


class Diagnostic:
    """A code diagnostic (error, warning, info)."""

    def __init__(self, severity: str, message: str, file_path: str,
                 line: int, col: int = 1, code: str = ""):
        self.severity = severity  # 'error', 'warning', 'info'
        self.message = message
        self.file_path = file_path
        self.line = line
        self.col = col
        self.code = code

    def __repr__(self):
        return (f"[{self.severity.upper()}] {Path(self.file_path).name}:"
                f"{self.line}:{self.col} {self.message}")


class QuickFix:
    """A suggested fix for a diagnostic."""

    def __init__(self, diagnostic: Diagnostic, description: str,
                 old_text: str, new_text: str, confidence: float = 1.0):
        self.diagnostic = diagnostic
        self.description = description
        self.old_text = old_text
        self.new_text = new_text
        self.confidence = confidence  # 0.0 to 1.0

    def __repr__(self):
        return f"🔧 {self.description} ({self.confidence:.0%})"


class QuickFixEngine:
    """Generate automated fixes for code diagnostics."""

    def __init__(self):
        self._fixers = [
            self._fix_unused_import,
            self._fix_missing_import,
            self._fix_undefined_variable,
            self._fix_indentation,
            self._fix_missing_self,
            self._fix_trailing_whitespace,
            self._fix_blank_lines,
        ]

    def generate_fixes(self, diagnostics: list[Diagnostic]) -> list[QuickFix]:
        """Generate automated fixes for a list of diagnostics."""
        fixes = []
        for diag in diagnostics:
            file_fixes = self._generate_for_diagnostic(diag)
            fixes.extend(file_fixes)
        return fixes

    def _generate_for_diagnostic(self, diag: Diagnostic) -> list[QuickFix]:
        """Generate fixes for a single diagnostic."""
        for fixer in self._fixers:
            try:
                fix = fixer(diag)
                if fix:
                    return [fix]
            except Exception:
                continue
        return []

    def apply_fix(self, fix: QuickFix) -> bool:
        """Apply a quick fix to the file."""
        path = Path(fix.diagnostic.file_path)
        if not path.exists():
            return False

        text = path.read_text(encoding='utf-8', errors='replace')
        if fix.old_text not in text:
            return False

        new_text = text.replace(fix.old_text, fix.new_text, 1)
        path.write_text(new_text)
        return True

    # ── Individual Fixers ──

    def _fix_unused_import(self, diag: Diagnostic) -> Optional[QuickFix]:
        """Remove unused imports."""
        msg = diag.message.lower()
        if 'unused import' not in msg and 'imported but unused' not in msg:
            return None

        path = Path(diag.file_path)
        if not path.exists():
            return None
        lines = path.read_text().splitlines()
        if diag.line > len(lines):
            return None

        line = lines[diag.line - 1]
        return QuickFix(
            diag, f"Remove unused import: '{line.strip()}'",
            line + '\n', '', confidence=0.8
        )

    def _fix_missing_import(self, diag: Diagnostic) -> Optional[QuickFix]:
        """Add missing imports for undefined names."""
        msg = diag.message.lower()
        if 'undefined name' not in msg and 'not defined' not in msg:
            return None

        # Extract the undefined name
        match = re.search(r"'(\w+)'", diag.message)
        if not match:
            return None
        name = match.group(1)

        # Common standard library imports
        stdlib_imports = {
            'os': 'import os',
            'sys': 'import sys',
            'json': 'import json',
            're': 'import re',
            'math': 'import math',
            'datetime': 'from datetime import datetime',
            'pathlib': 'from pathlib import Path',
            'typing': 'from typing import Optional, List, Dict',
            'collections': 'import collections',
            'functools': 'import functools',
            'itertools': 'import itertools',
        }

        if name in stdlib_imports:
            import_stmt = stdlib_imports[name] + '\n'
            return QuickFix(
                diag, f"Add missing import: {stdlib_imports[name]}",
                '', import_stmt, confidence=0.6
            )
        return None

    def _fix_undefined_variable(self, diag: Diagnostic) -> Optional[QuickFix]:
        """Fix undefined variable by suggesting a definition."""
        msg = diag.message.lower()
        if 'undefined variable' not in msg and 'not defined' not in msg:
            return None

        match = re.search(r"'(\w+)'", diag.message)
        if not match:
            return None
        name = match.group(1)

        # Skip if it looks like it should be imported
        if name[0].isupper() and len(name) > 1:
            return None

        return QuickFix(
            diag, f"Add local variable: {name} = None",
            '', f"{name} = None\n", confidence=0.3
        )

    def _fix_indentation(self, diag: Diagnostic) -> Optional[QuickFix]:
        """Fix inconsistent indentation."""
        msg = diag.message.lower()
        if 'indentation' not in msg and 'indent' not in msg:
            return None

        path = Path(diag.file_path)
        if not path.exists():
            return None
        lines = path.read_text().splitlines()
        if diag.line > len(lines):
            return None

        line = lines[diag.line - 1]
        # Count current indentation
        current_indent = len(line) - len(line.lstrip())
        # Fix to 4-space multiples
        fixed_indent = (current_indent // 4) * 4

        if fixed_indent == current_indent:
            return None

        fixed_line = ' ' * fixed_indent + line.lstrip()
        return QuickFix(
            diag, f"Fix indentation at line {diag.line}",
            line, fixed_line, confidence=0.9
        )

    def _fix_missing_self(self, diag: Diagnostic) -> Optional[QuickFix]:
        """Add 'self.' prefix to method-local references."""
        msg = diag.message.lower()
        if 'self' not in msg and 'not defined in method' not in msg:
            return None

        match = re.search(r"'(\w+)'", diag.message)
        if not match:
            return None
        name = match.group(1)

        # Add self. prefix to the first occurrence on the line
        path = Path(diag.file_path)
        if not path.exists():
            return None
        lines = path.read_text().splitlines()
        if diag.line > len(lines):
            return None

        line = lines[diag.line - 1]
        fixed_line = line.replace(f" {name}", f" self.{name}", 1)

        if fixed_line == line:
            # Try at start
            fixed_line = line.replace(f"{name}", f"self.{name}", 1)

        if fixed_line != line:
            return QuickFix(
                diag, f"Prefix with self.: self.{name}",
                line, fixed_line, confidence=0.7
            )
        return None

    def _fix_trailing_whitespace(self, diag: Diagnostic) -> Optional[QuickFix]:
        """Remove trailing whitespace."""
        msg = diag.message.lower()
        if 'trailing whitespace' not in msg:
            return None

        path = Path(diag.file_path)
        if not path.exists():
            return None
        lines = path.read_text().splitlines()
        if diag.line > len(lines):
            return None

        line = lines[diag.line - 1]
        stripped = line.rstrip()
        if stripped == line:
            return None

        return QuickFix(
            diag, "Remove trailing whitespace",
            line, stripped, confidence=0.95
        )

    def _fix_blank_lines(self, diag: Diagnostic) -> Optional[QuickFix]:
        """Fix too many/few blank lines."""
        msg = diag.message.lower()
        if 'blank lines' not in msg and 'too many' not in msg and 'too few' not in msg:
            return None

        path = Path(diag.file_path)
        if not path.exists():
            return None
        lines = path.read_text().splitlines()
        if diag.line > len(lines):
            return None

        line = lines[diag.line - 1]
        if line.strip() == '':
            # Remove extra blank line
            return QuickFix(
                diag, "Remove extra blank line",
                line + '\n', '', confidence=0.9
            )
        return None


# Tests
if __name__ == "__main__":
    import tempfile

    engine = QuickFixEngine()

    # Test unused import
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.py"
        path.write_text("import os\nimport math\n\nprint('hello')\n")

        diag = Diagnostic("warning", "'os' imported but unused",
                          str(path), 1, 1, "unused-import")
        fixes = engine.generate_fixes([diag])
        assert len(fixes) > 0, "Expected at least 1 fix"
        assert "unused import" in fixes[0].description.lower()

    # Test missing import
    diag2 = Diagnostic("error", "undefined name 'os'",
                        "/tmp/test.py", 3, 1, "undefined-variable")
    fixes2 = engine.generate_fixes([diag2])
    assert len(fixes2) > 0
    assert 'import os' in fixes2[0].new_text

    # Test trailing whitespace
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.py"
        path.write_text("hello   \nworld\n")

        diag3 = Diagnostic("warning", "trailing whitespace",
                           str(path), 1, 7, "trailing-whitespace")
        fixes3 = engine.generate_fixes([diag3])
        assert len(fixes3) > 0
        assert engine.apply_fix(fixes3[0])
        content = path.read_text()
        assert "hello" in content
        assert "hello   " not in content  # whitespace removed

    print("✅ quick_fix.py all tests passed!")
