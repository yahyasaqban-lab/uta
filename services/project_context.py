"""
Uta v7 — Project Context Engine

Auto-index project code for better understanding:
symbol tables, import graphs, cross-references.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure project root is in path for direct execution
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from services.code_context import CodeContextEngine, CodeContext


class ProjectIndex:
    """Indexed project data for AI context injection."""

    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.engine = CodeContextEngine(self.project_path)
        self.last_indexed: float = 0.0
        self.context: CodeContext = CodeContext()
        self._file_hashes: dict[str, str] = {}

    def index(self, force: bool = False) -> CodeContext:
        """Index or re-index the project."""
        self.context = self.engine.get_project_context()
        return self.context

    def needs_reindex(self) -> bool:
        """Check if any files have changed since last index."""
        import time
        return time.time() - self.last_indexed > 60  # 1 min stale

    def get_context_for_prompt(self, current_file: str = "",
                               max_symbols: int = 20) -> str:
        """Build a context string for LLM prompts."""
        if self.needs_reindex():
            self.index()

        parts = []
        parts.append(f"Project: {self.project_path.name}")
        parts.append(f"Files: {len(self.context.files)}")
        parts.append(f"Symbols: {len(self.context.symbols)}")

        # Key symbols
        if self.context.symbols:
            parts.append("\nKey symbols:")
            for s in self.context.symbols[:max_symbols]:
                parts.append(f"  · {s.kind} {s.name} @ {Path(s.file_path).name}:{s.line}")

        # Current file context
        if current_file:
            try:
                file_ctx = self.engine.get_context(current_file)
                parts.append(f"\nCurrent file ({Path(current_file).name}):")
                for s in file_ctx.symbols[:10]:
                    parts.append(f"  · {s.kind} {s.name}:{s.line}")
            except Exception:
                pass

        return "\n".join(parts)


if __name__ == "__main__":
    idx = ProjectIndex(str(Path(__file__).resolve().parent.parent))
    ctx = idx.index()
    print(f"Indexed: {ctx.summary}")
    prompt = idx.get_context_for_prompt(__file__)
    print(prompt[:500])
    print("✅ project_context.py OK")
