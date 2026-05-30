"""Uta — Enhanced diff viewer (/diff).

Shows inline diffs of git changes, file history, and between any two states.

Usage:
  /diff                     → staged/unstaged changes
  /diff file.py             → diff for a specific file + history
  /diff HEAD~1              → diff against previous commit
  /diff HEAD~3 HEAD         → diff between two commits
"""

import difflib, subprocess
from pathlib import Path


def show_diff(cwd: Path, a: str = ".", b: str | None = None) -> str:
    """Show enhanced diff with context."""
    try:
        if b:
            # Diff between two refs
            r = subprocess.run(
                ["git", "diff", a, b],
                capture_output=True, text=True, timeout=10, cwd=cwd
            )
        elif a != ".":
            # Check if it's a file or a ref
            fp = cwd / a
            if fp.exists():
                # Diff a specific file
                r = subprocess.run(
                    ["git", "diff", "--", a],
                    capture_output=True, text=True, timeout=10, cwd=cwd
                )
                if not r.stdout.strip():
                    # Try HEAD:file
                    r = subprocess.run(
                        ["git", "diff", "HEAD", "--", a],
                        capture_output=True, text=True, timeout=10, cwd=cwd
                    )
            else:
                # Treat as git ref
                r = subprocess.run(
                    ["git", "diff", a],
                    capture_output=True, text=True, timeout=10, cwd=cwd
                )
        else:
            # Default: working tree changes
            r = subprocess.run(
                ["git", "diff"],
                capture_output=True, text=True, timeout=10, cwd=cwd
            )

        if r.returncode != 0:
            return f"git diff error: {r.stderr[:500]}"

        raw = r.stdout
        if not raw.strip():
            return "No changes found."

        return _format_diff(raw)

    except Exception as e:
        return f"diff error: {e}"


def _format_diff(raw: str) -> str:
    """Format diff with enhanced readability."""
    lines = raw.split("\n")
    result = []
    file_count = 0
    for line in lines:
        if line.startswith("diff --git"):
            file_count += 1
            # Extract filename
            parts = line.split()
            if len(parts) >= 4:
                fn = parts[3].replace("b/", "", 1)
                result.append(f"\n📄 {fn}")
        elif line.startswith("@@"):
            result.append(f"  {line}")
        elif line.startswith("---") or line.startswith("+++"):
            continue  # Skip, we show file header
        elif line.startswith("+"):
            result.append(f"  +{line[1:]}")
        elif line.startswith("-"):
            result.append(f"  -{line[1:]}")
        else:
            result.append(f"  {line}")

    return "\n".join(result[:80]) + ("\n... (truncated)" if len(result) > 80 else "")


def file_history(path: Path, max_entries: int = 5) -> str:
    """Show the git log for a specific file."""
    try:
        r = subprocess.run(
            ["git", "log", f"--max-count={max_entries}", "--oneline", "--", str(path)],
            capture_output=True, text=True, timeout=10, cwd=path.parent
        )
        if r.returncode != 0 or not r.stdout.strip():
            return "No history for this file."
        return f"📜 History for {path.name}:\n{r.stdout.strip()}"
    except Exception as e:
        return f"history error: {e}"
