"""Uta v6 — TUI: File Tree Pane

Sidebar file browser with directory navigation.
"""

from __future__ import annotations

import os
from pathlib import Path

from textual.widgets import Static, Tree
from textual.containers import Vertical
from textual.widgets.tree import TreeNode


class FileTreePane(Vertical):
    """Sidebar file browser."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._root_path: Path | None = None

    def compose(self):
        yield Static("📁 Files", id="ft-header")
        yield Tree("", id="ft-tree")

    def on_mount(self):
        self._root_path = Path.cwd()
        self._build_tree()

    def set_root(self, path: str | Path):
        self._root_path = Path(path).resolve()
        self._build_tree()

    def _build_tree(self):
        tree = self.query_one("#ft-tree", Tree)
        tree.clear()

        if not self._root_path or not self._root_path.exists():
            return

        root = tree.root
        root.label = f"📁 {self._root_path.name}"
        root.data = str(self._root_path)
        root.expand()

        self._populate_tree(root, self._root_path, depth=0, max_depth=4)

    def _populate_tree(self, node: TreeNode, path: Path, depth: int, max_depth: int):
        if depth > max_depth:
            return

        try:
            entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            return

        for entry in entries:
            if entry.name.startswith(".") and depth == 0:
                continue
            if entry.name == "__pycache__":
                continue
            if entry.name == ".git" and depth == 0:
                continue

            if entry.is_dir():
                child = node.add(f"📁 {entry.name}", data=str(entry))
                child.expand()
                self._populate_tree(child, entry, depth + 1, max_depth)
            else:
                node.add(f"📄 {entry.name}", data=str(entry))

    def on_tree_node_selected(self, event: Tree.NodeSelected):
        """Handle file selection from tree."""
        path = event.node.data
        if path and Path(path).is_file():
            # Notify the parent app to open this file
            self.post_message(self.FileSelected(str(path)))

    class FileSelected(Static.Message):
        def __init__(self, path: str):
            super().__init__()
            self.path = path
