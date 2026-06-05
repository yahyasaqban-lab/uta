"""
Uta v7 — Multi-file Edit Engine

Apply multiple file edits transactionally (all or nothing).
Supports preview, rollback, and edit history.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Optional

# Ensure project root is in path for direct execution
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in os.environ.get("PYTHONPATH", ""):
    import sys
    if str(_project_root) not in sys.path:
        sys.path.insert(0, str(_project_root))

from services.diff_viewer import diff_text_to_old, DiffResult


class FileEdit:
    """A single atomic file edit operation."""

    def __init__(self, path: str, old_string: str, new_string: str):
        self.path = path
        self.old_string = old_string
        self.new_string = new_string
        self._backup: Optional[str] = None

    def preview(self) -> DiffResult:
        """Preview what this edit will change."""
        if os.path.exists(self.path):
            with open(self.path) as f:
                current = f.read()
            new_text = current.replace(self.old_string, self.new_string, 1)
            return diff_text_to_old(new_text, self.path)
        return diff_text_to_old(self.new_string, self.path)

    def apply(self) -> bool:
        """Apply the edit. Returns True if successful."""
        if not os.path.exists(self.path):
            # New file
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, 'w') as f:
                f.write(self.new_string)
            return True

        # Backup original
        with open(self.path) as f:
            self._backup = f.read()

        if self.old_string not in self._backup:
            return False  # Can't find old_string

        new_content = self._backup.replace(self.old_string, self.new_string, 1)
        with open(self.path, 'w') as f:
            f.write(new_content)
        return True

    def rollback(self) -> bool:
        """Rollback this edit. Returns True if successful."""
        if self._backup is not None and os.path.exists(self.path):
            with open(self.path, 'w') as f:
                f.write(self._backup)
            self._backup = None
            return True
        return False


class EditBatch:
    """A transaction of multiple file edits."""

    def __init__(self, edits: Optional[list[FileEdit]] = None):
        self.edits = edits or []
        self._applied: list[FileEdit] = []

    def add(self, edit: FileEdit):
        self.edits.append(edit)

    def preview(self) -> list[tuple[FileEdit, DiffResult]]:
        """Preview all edits."""
        return [(e, e.preview()) for e in self.edits]

    def apply(self) -> tuple[bool, list[str]]:
        """Apply all edits transactionally.

        Returns:
            Tuple of (success, list of error messages)
        """
        errors = []
        self._applied.clear()

        for edit in self.edits:
            if edit.apply():
                self._applied.append(edit)
            else:
                errors.append(f"Failed: {edit.path}")

        if errors:
            # Rollback all applied edits
            self.rollback()
            return False, errors

        return True, []

    def rollback(self) -> list[str]:
        """Rollback all applied edits."""
        messages = []
        for edit in reversed(self._applied):
            if edit.rollback():
                messages.append(f"Rolled back: {edit.path}")
            else:
                messages.append(f"Rollback failed: {edit.path}")
        self._applied.clear()
        return messages

    def summary(self) -> str:
        """Get a human-readable summary of the batch."""
        parts = [f"📦 {len(self.edits)} file(s)"]
        for edit in self.edits:
            name = Path(edit.path).name
            parts.append(f"  · {name}")
        return "\n".join(parts)


class EditHistory:
    """Track edit history for undo/redo."""

    def __init__(self, max_size: int = 50):
        self._undo_stack: list[EditBatch] = []
        self._redo_stack: list[EditBatch] = []
        self._max_size = max_size

    def push(self, batch: EditBatch):
        """Record a completed edit batch."""
        self._undo_stack.append(batch)
        self._redo_stack.clear()
        if len(self._undo_stack) > self._max_size:
            self._undo_stack.pop(0)

    def undo(self) -> Optional[EditBatch]:
        """Undo the last batch. Returns the rolled-back batch."""
        if not self._undo_stack:
            return None
        batch = self._undo_stack.pop()
        batch.rollback()
        self._redo_stack.append(batch)
        return batch

    def redo(self) -> Optional[EditBatch]:
        """Redo the last undone batch."""
        if not self._redo_stack:
            return None
        batch = self._redo_stack.pop()
        success, errors = batch.apply()
        if success:
            self._undo_stack.append(batch)
            return batch
        return None

    @property
    def can_undo(self) -> bool:
        return len(self._undo_stack) > 0

    @property
    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0


# Tests
if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        # Test single edit
        path = Path(tmp) / "test.txt"
        path.write_text("hello world")

        edit = FileEdit(str(path), "hello", "hi")
        preview = edit.preview()
        assert preview.has_changes

        assert edit.apply()
        assert path.read_text() == "hi world"

        assert edit.rollback()
        assert path.read_text() == "hello world"

        # Test batch
        file1 = Path(tmp) / "a.txt"
        file2 = Path(tmp) / "b.txt"
        file1.write_text("alpha")
        file2.write_text("beta")

        batch = EditBatch([
            FileEdit(str(file1), "alpha", "ALPHA"),
            FileEdit(str(file2), "beta", "BETA"),
        ])

        success, errors = batch.apply()
        assert success
        assert file1.read_text() == "ALPHA"
        assert file2.read_text() == "BETA"

        msgs = batch.rollback()
        assert len(msgs) == 2
        assert file1.read_text() == "alpha"

        # Test new file creation
        new_path = Path(tmp) / "new.txt"
        edit = FileEdit(str(new_path), "", "fresh content")
        assert edit.apply()
        assert new_path.read_text() == "fresh content"

        # Test history
        history = EditHistory()
        history.push(batch)
        assert history.can_undo
        assert not history.can_redo

        print("✅ multi_edit.py all tests passed!")
