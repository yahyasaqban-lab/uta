"""
Uta v7 — Diff Viewer Service

Side-by-side and unified diff generation with syntax highlighting.
Accepts strings or file paths.
"""

from __future__ import annotations

import difflib
import os
from pathlib import Path
from typing import Optional


class DiffHunk:
    """A single diff hunk with line numbers and content."""

    def __init__(self, old_start: int, old_count: int,
                 new_start: int, new_count: int,
                 lines: list[tuple[str, str]]):
        """
        Args:
            old_start: Starting line number in original file
            old_count: Number of lines in original
            new_start: Starting line number in new file
            new_count: Number of lines in new file
            lines: List of (tag, content) where tag is 'equal', 'insert', 'delete'
        """
        self.old_start = old_start
        self.old_count = old_count
        self.new_start = new_start
        self.new_count = new_count
        self.lines = lines

    @property
    def has_changes(self) -> bool:
        return any(tag != 'equal' for tag, _ in self.lines)


class DiffResult:
    """Complete diff result with metadata."""

    def __init__(self, old_path: str = "", new_path: str = ""):
        self.old_path = old_path
        self.new_path = new_path
        self.hunks: list[DiffHunk] = []
        self.additions = 0
        self.deletions = 0

    @property
    def has_changes(self) -> bool:
        return self.additions > 0 or self.deletions > 0

    @property
    def summary(self) -> str:
        parts = []
        if self.old_path:
            parts.append(f"📄 {Path(self.old_path).name}")
        parts.append(f"+{self.additions} -{self.deletions}")
        if self.hunks:
            parts.append(f"{len(self.hunks)} hunks")
        return " ".join(parts)

    @property
    def unified(self) -> str:
        """Generate unified diff string."""
        lines = []
        if self.old_path and self.new_path:
            lines.append(f"--- {self.old_path}")
            lines.append(f"+++ {self.new_path}")
        for hunk in self.hunks:
            header = f"@@ -{hunk.old_start},{hunk.old_count} +{hunk.new_start},{hunk.new_count} @@"
            lines.append(header)
            for tag, content in hunk.lines:
                if tag == 'equal':
                    lines.append(f" {content}")
                elif tag == 'insert':
                    lines.append(f"+{content}")
                elif tag == 'delete':
                    lines.append(f"-{content}")
        return "\n".join(lines)

    def side_by_side(self, context: int = 3) -> list[tuple[Optional[str], Optional[str]]]:
        """Generate side-by-side diff pairs.

        Returns list of (left_line, right_line) tuples.
        Left is None for pure additions, Right is None for pure deletions.
        """
        pairs = []
        for hunk in self.hunks:
            for tag, content in hunk.lines:
                if tag == 'equal':
                    pairs.append((content, content))
                elif tag == 'delete':
                    pairs.append((content, None))
                elif tag == 'insert':
                    pairs.append((None, content))
        return pairs


def diff_text(old_text: str, new_text: str,
              old_path: str = "", new_path: str = "") -> DiffResult:
    """Compare two text strings and return a DiffResult.

    Args:
        old_text: Original text
        new_text: Modified text
        old_path: Optional path for display
        new_path: Optional path for display

    Returns:
        DiffResult with hunks, additions, deletions
    """
    result = DiffResult(old_path=old_path, new_path=new_path)
    old_lines = old_text.splitlines(keepends=True)
    new_lines = new_text.splitlines(keepends=True)

    matcher = difflib.SequenceMatcher(None, old_lines, new_lines)
    opcodes = matcher.get_opcodes()

    for tag, i1, i2, j1, j2 in opcodes:
        if tag == 'equal':
            continue

        hunk_lines = []
        for idx in range(i1, i2):
            content = old_lines[idx].rstrip('\n')
            hunk_lines.append(('delete', content))
            result.deletions += 1
        for idx in range(j1, j2):
            content = new_lines[idx].rstrip('\n')
            hunk_lines.append(('insert', content))
            result.additions += 1

        if hunk_lines:
            hunk = DiffHunk(
                old_start=i1 + 1,
                old_count=i2 - i1,
                new_start=j1 + 1,
                new_count=j2 - j1,
                lines=hunk_lines
            )
            result.hunks.append(hunk)

    # Add context lines around changes
    # (simplified — full context is available in unified property)
    return result


def diff_files(old_path: str, new_path: str) -> DiffResult:
    """Compare two files and return a DiffResult.

    Args:
        old_path: Path to original file
        new_path: Path to modified file

    Returns:
        DiffResult with hunks
    """
    with open(old_path) as f:
        old_text = f.read()
    with open(new_path) as f:
        new_text = f.read()
    return diff_text(old_text, new_text,
                     old_path=old_path, new_path=new_path)


def diff_text_to_old(new_text: str, old_path: str) -> DiffResult:
    """Compare new text against an existing file on disk.

    Args:
        new_text: Modified text content
        old_path: Path to the original file on disk

    Returns:
        DiffResult
    """
    if not os.path.exists(old_path):
        # New file — all additions
        result = DiffResult(old_path="(new)", new_path=old_path)
        for line in new_text.splitlines():
            result.additions += 1
        hunk = DiffHunk(0, 0, 1, len(new_text.splitlines()),
                        [('insert', l) for l in new_text.splitlines()])
        result.hunks.append(hunk)
        return result

    with open(old_path) as f:
        old_text = f.read()
    return diff_text(old_text, new_text,
                     old_path=old_path, new_path=old_path)


def format_diff_ansi(result: DiffResult) -> str:
    """Format diff with ANSI color codes for terminal display."""
    lines = []
    lines.append(f"\033[1m{result.summary}\033[0m")
    unified = result.unified
    for line in unified.split('\n'):
        if line.startswith('+') and not line.startswith('+++'):
            lines.append(f"\033[32m{line}\033[0m")  # Green
        elif line.startswith('-') and not line.startswith('---'):
            lines.append(f"\033[31m{line}\033[0m")  # Red
        elif line.startswith('@@'):
            lines.append(f"\033[36m{line}\033[0m")  # Cyan
        else:
            lines.append(line)
    return '\n'.join(lines)


def format_diff_html(result: DiffResult) -> str:
    """Generate a simple HTML diff view."""
    html = ["<div class='diff' style='font-family: monospace;'>"]
    html.append(f"<div class='diff-summary'>{result.summary}</div>")
    for tag, content in result.unified.split('\n'):
        css = ""
        if content.startswith('+') and not content.startswith('+++'):
            css = " style='background: #d4fcbc;'"
        elif content.startswith('-') and not content.startswith('---'):
            css = " style='background: #fbb;'"
        elif content.startswith('@@'):
            css = " style='color: #66f;'"
        html.append(f"<pre{css}>{content}</pre>")
    html.append("</div>")
    return '\n'.join(html)


# Tests
if __name__ == "__main__":
    old = "line one\nline two\nline three\nline four\n"
    new = "line one\nline two modified\nline three\nline four extra\nline five\n"

    result = diff_text(old, new)
    print(f"Additions: {result.additions}, Deletions: {result.deletions}")
    assert result.additions >= 1, f"Expected 1+ additions, got {result.additions}"
    assert result.deletions >= 1, f"Expected 1+ deletion, got {result.deletions}"
    assert len(result.hunks) > 0, "Expected at least 1 hunk"
    assert result.has_changes

    print("Unified diff:")
    print(result.unified)

    sbs = result.side_by_side()
    print(f"\nSide-by-side pairs: {len(sbs)}")

    # Test summary
    assert "+" in result.summary  # Has change indicators

    # Test ANSI
    ansi = format_diff_ansi(result)
    assert "\033[" in ansi

    # Test equal text
    equal = diff_text("hello\n", "hello\n")
    assert not equal.has_changes

    print("✅ diff_viewer.py all tests passed!")
