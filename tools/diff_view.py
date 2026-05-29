"""diff_view.py — Side-by-side diff viewer for Uta v6.

Provides DiffViewer class and convenience functions for unified, side-by-side,
file-level, directory, and git-style diffs using Python's difflib.
Cross-platform, no external dependencies.
"""

import difflib
import os

# ── ANSI color codes ──────────────────────────────────────────────────────

class _C:
    GREEN = "\033[92m"
    RED = "\033[91m"
    CYAN = "\033[96m"
    YELLOW = "\033[93m"
    MAGENTA = "\033[95m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RESET = "\033[0m"


def _color(text, code):
    return f"{code}{text}{_C.RESET}" if code else text


# ── DiffViewer class ─────────────────────────────────────────────────────

class DiffViewer:
    """Unified / side-by-side diff viewer with ANSI colored output."""

    def __init__(self, mode="unified", width=80, context=3):
        if mode not in ("unified", "side_by_side"):
            raise ValueError(f"Unknown mode: {mode!r}")
        self.mode = mode
        self.width = width
        self.context = context

    # ── String-level diff ───────────────────────────────────────────────

    def diff_strings(self, a, b, label_a="", label_b=""):
        """Return colored diff of two strings/lists-of-lines."""
        if isinstance(a, str):
            a = a.splitlines(keepends=True)
        if isinstance(b, str):
            b = b.splitlines(keepends=True)
        diff = list(difflib.unified_diff(a, b, fromfile=label_a, tofile=label_b, n=self.context))
        if self.mode == "side_by_side":
            return self._format_side_by_side(diff)
        return self._format_unified(diff)

    # ── File-level diff ─────────────────────────────────────────────────

    def diff_files(self, path_a, path_b):
        """Diff two files on disk."""
        def _read(p):
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    return f.readlines()
            except FileNotFoundError:
                return []
        return self.diff_strings(_read(path_a), _read(path_b), label_a=path_a, label_b=path_b)

    # ── Directory diff ──────────────────────────────────────────────────

    def diff_dirs(self, dir_a, dir_b):
        """Recursively diff two directories."""
        from filecmp import dircmp

        lines = []
        dc = dircmp(dir_a, dir_b)

        def _walk(cmp, prefix=""):
            for name in cmp.left_only:
                lines.append(_color(f"Only in {cmp.left}: {prefix}{name}", _C.RED))
            for name in cmp.right_only:
                lines.append(_color(f"Only in {cmp.right}: {prefix}{name}", _C.GREEN))
            for name in cmp.diff_files:
                lines.append(_color(f"Differs: {prefix}{name}", _C.YELLOW))
                sub = self.diff_files(os.path.join(cmp.left, name), os.path.join(cmp.right, name))
                for line in sub.splitlines():
                    lines.append("  " + line)
            for sub_cmp in cmp.subdirs.values():
                _walk(sub_cmp, prefix + sub_cmp.left.split(os.sep)[-1] + "/")

        _walk(dc)
        return "\n".join(lines) if lines else "(directories are identical)"

    # ── Git diff ────────────────────────────────────────────────────────

    def git_diff(self, repo_path, file_path=None):
        """Run ``git diff`` and return colorised output."""
        import subprocess
        cmd = ["git", "-C", repo_path, "diff"]
        if file_path:
            cmd.extend(["--", file_path])
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            raw = result.stdout
        except FileNotFoundError:
            return _color("Error: git not found", _C.RED)
        except subprocess.CalledProcessError as e:
            return _color(f"git error: {e}", _C.RED)
        if not raw.strip():
            return "(no changes)"
        return self._colorise_git_output(raw)

    # ── Patch application ───────────────────────────────────────────────

    @staticmethod
    def apply_patch(content, patch_text):
        """Apply a unified-diff patch to content."""
        return _simple_patch(content, patch_text)

    # ── Statistics ──────────────────────────────────────────────────────

    @staticmethod
    def stats(a, b):
        """Return {'additions', 'deletions', 'changes'} counts."""
        if isinstance(a, str):
            a = a.splitlines()
        if isinstance(b, str):
            b = b.splitlines()
        sm = difflib.SequenceMatcher(None, a, b)
        additions = deletions = changes = 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "insert":
                additions += j2 - j1
            elif tag == "delete":
                deletions += i2 - i1
            elif tag == "replace":
                changes += max(i2 - i1, j2 - j1)
        return {"additions": additions, "deletions": deletions, "changes": changes}

    # ── Internal formatting ─────────────────────────────────────────────

    @staticmethod
    def _format_unified(diff_lines):
        out = []
        for line in diff_lines:
            if line.startswith("+++") or line.startswith("---"):
                out.append(_color(line.rstrip(), _C.CYAN))
            elif line.startswith("@@"):
                out.append(_color(line.rstrip(), _C.MAGENTA))
            elif line.startswith("+"):
                out.append(_color(line.rstrip(), _C.GREEN))
            elif line.startswith("-"):
                out.append(_color(line.rstrip(), _C.RED))
            else:
                out.append(line.rstrip())
        return "\n".join(out)

    def _format_side_by_side(self, diff_lines):
        """Render unified diff as two-column colored view."""
        left, right = [], []
        entries = []
        for line in diff_lines:
            if line.startswith("---") or line.startswith("+++") or line.startswith("@@"):
                entries.append(("c", line.rstrip()))
            elif line.startswith("+"):
                entries.append(("+", line[1:].rstrip()))
            elif line.startswith("-"):
                entries.append(("-", line[1:].rstrip()))
            else:
                entries.append((" ", line.rstrip()))

        half = max(self.width // 2 - 2, 10)
        for op, text in entries:
            if op == "c":
                left.append(_color(text, _C.CYAN))
                right.append("")
            elif op == " ":
                left.append(text[:half])
                right.append(text[:half])
            elif op == "-":
                left.append(_color(text[:half], _C.RED))
                right.append("")
            elif op == "+":
                left.append("")
                right.append(_color(text[:half], _C.GREEN))

        max_lines = max(len(left), len(right))
        left += [""] * (max_lines - len(left))
        right += [""] * (max_lines - len(right))
        return "\n".join(f"{l:<{half}} | {r:<{half}}" for l, r in zip(left, right))

    @staticmethod
    def _colorise_git_output(raw):
        """Add ANSI colours to raw git diff output."""
        out = []
        for line in raw.splitlines():
            if line.startswith("diff --git"):
                out.append(_color(line, _C.BOLD))
            elif line.startswith("---") or line.startswith("+++"):
                out.append(_color(line, _C.CYAN))
            elif line.startswith("@@"):
                out.append(_color(line, _C.MAGENTA))
            elif line.startswith("+"):
                out.append(_color(line, _C.GREEN))
            elif line.startswith("-"):
                out.append(_color(line, _C.RED))
            elif line.startswith("rename") or line.startswith("similarity"):
                out.append(_color(line, _C.DIM))
            else:
                out.append(line)
        return "\n".join(out)


# ── Internal hunk application helper ─────────────────────────────────────

def _simple_patch(content, patch_text):
    """Apply unified diff patch to content string."""
    import re
    if not patch_text.strip():
        return content
    source = content.splitlines(keepends=True)
    result = list(source)
    hunk_header = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
    current_hunk = None
    hunk_lines = []
    for line in patch_text.splitlines(keepends=True):
        m = hunk_header.match(line)
        if m:
            if current_hunk is not None:
                result = _apply_hunk(result, current_hunk, hunk_lines)
            current_hunk = (int(m.group(1)), int(m.group(2) or 1), int(m.group(3)), int(m.group(4) or 1))
            hunk_lines = []
        elif current_hunk is not None:
            hunk_lines.append(line)
    if current_hunk is not None:
        result = _apply_hunk(result, current_hunk, hunk_lines)
    return "".join(result)


def _apply_hunk(source, hunk, hunk_lines):
    """Apply a single parsed hunk to source lines."""
    old_start, old_count, _, _ = hunk
    idx = old_start - 1
    before = source[:idx]
    after = source[idx + old_count:] if old_count > 0 else source[idx:]
    new_lines = [line[1:] for line in hunk_lines if line.startswith(" ") or line.startswith("+")]
    return before + new_lines + after


# ── Convenience module-level functions ───────────────────────────────────

def unified_diff(a, b, label_a="", label_b=""):
    return DiffViewer(mode="unified").diff_strings(a, b, label_a, label_b)


def side_by_side_diff(a, b, width=80):
    return DiffViewer(mode="side_by_side", width=width).diff_strings(a, b)


def file_diff(path_a, path_b):
    return DiffViewer().diff_files(path_a, path_b)


def git_diff(repo_path, file_path=None):
    return DiffViewer().git_diff(repo_path, file_path)


def apply_patch(content, patch_text):
    return DiffViewer.apply_patch(content, patch_text)


def diff_stats(content_a, content_b):
    return DiffViewer.stats(content_a, content_b)
