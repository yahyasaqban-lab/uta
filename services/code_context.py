"""
Uta v7 — Code Context Engine

Extract code context from projects: symbols, imports, scope detection,
related files, and go-to-definition via AST parsing.
"""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Optional


class CodeSymbol:
    """A code symbol (function, class, variable)."""

    def __init__(self, name: str, kind: str, file_path: str,
                 line: int, col: int, end_line: int = 0):
        self.name = name
        self.kind = kind  # 'function', 'class', 'variable', 'method', 'import'
        self.file_path = file_path
        self.line = line
        self.col = col
        self.end_line = end_line or line

    def __repr__(self):
        return f"<{self.kind} {self.name} @ {Path(self.file_path).name}:{self.line}>"


class ImportInfo:
    """A parsed import statement."""

    def __init__(self, module: str, names: list[str], line: int):
        self.module = module
        self.names = names
        self.line = line


class CodeContext:
    """Extracted code context from a project."""

    def __init__(self):
        self.symbols: list[CodeSymbol] = []
        self.imports: list[ImportInfo] = []
        self.files: list[str] = []
        self.current_function: Optional[CodeSymbol] = None
        self.current_class: Optional[CodeSymbol] = None

    @property
    def summary(self) -> str:
        """Human-readable summary."""
        funcs = sum(1 for s in self.symbols if s.kind == 'function')
        classes = sum(1 for s in self.symbols if s.kind == 'class')
        return (f"{len(self.files)} files, {funcs} functions, "
                f"{classes} classes, {len(self.imports)} imports")


class CodeContextEngine:
    """Extract and manage code context from projects."""

    SUPPORTED_EXTENSIONS = {'.py', '.js', '.ts', '.rs', '.go', '.java',
                            '.cpp', '.c', '.h', '.hpp', '.rb', '.swift'}

    def __init__(self, root_dir: str | Path):
        self.root = Path(root_dir).resolve()
        self._ignore_dirs = {
            '__pycache__', 'node_modules', '.git', 'venv', '.venv',
            '.env', 'dist', 'build', '.tox', '.eggs', 'eggs',
            '.mypy_cache', '.pytest_cache', '.ruff_cache',
        }
        self._cache: dict[str, CodeContext] = {}

    def get_context(self, file_path: str | Path,
                    include_related: bool = True) -> CodeContext:
        """Extract context for a specific file."""
        path = Path(file_path).resolve()
        cache_key = str(path)
        if cache_key in self._cache:
            return self._cache[cache_key]

        if not path.exists():
            return CodeContext()

        context = CodeContext()
        text = path.read_text(encoding='utf-8', errors='replace')

        # Parse imports
        context.imports = self._parse_imports(text)
        context.files = [str(path)]
        context.symbols = self._parse_symbols(text, str(path))

        # Add related files
        if include_related:
            context.files.extend(self._find_related_files(path))

        self._cache[cache_key] = context
        return context

    def get_project_context(self) -> CodeContext:
        """Get context for the entire project (key files)."""
        context = CodeContext()
        python_files = []

        for ext in ['.py', '.js', '.ts', '.rs', '.go']:
            python_files.extend(
                self.root.rglob(f'*{ext}')
            )

        for f in python_files[:50]:  # Cap at 50 files
            if any(ign in f.parts for ign in self._ignore_dirs):
                continue
            try:
                fc = self.get_context(f, include_related=False)
                context.symbols.extend(fc.symbols)
                context.imports.extend(fc.imports)
                context.files.append(str(f))
            except Exception:
                pass

        return context

    def go_to_definition(self, name: str,
                         current_file: str | Path = "") -> Optional[CodeSymbol]:
        """Find where a symbol is defined."""
        search_file = Path(current_file).resolve() if current_file else None
        context = self.get_project_context()

        for sym in context.symbols:
            if sym.name == name:
                return sym

        # Check imports
        if search_file:
            ctx = self.get_context(search_file)
            for imp in ctx.imports:
                if name in imp.names:
                    # Look in imported module
                    module_path = self._resolve_module_path(imp.module)
                    if module_path:
                        return CodeSymbol(name, 'import', str(module_path), imp.line, 1)

        return None

    def get_scope(self, file_path: str | Path, line: int) -> CodeContext:
        """Get scope information at a specific line."""
        context = self.get_context(file_path)
        result = CodeContext()

        for sym in context.symbols:
            if sym.line <= line <= sym.end_line:
                if sym.kind == 'class':
                    result.current_class = sym
                elif sym.kind == 'function':
                    result.current_function = sym

        result.symbols = context.symbols
        result.imports = context.imports
        return result

    def _parse_imports(self, text: str) -> list[ImportInfo]:
        """Parse import statements from Python source."""
        imports = []
        try:
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                    imports.append(ImportInfo(names[0], names, node.lineno))
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    names = [alias.name for alias in node.names]
                    imports.append(ImportInfo(module, names, node.lineno))
        except SyntaxError:
            # Fallback: regex-based import detection
            for i, line in enumerate(text.splitlines(), 1):
                m = re.match(r'^\s*(?:from\s+(\S+)\s+)?import\s+(.+)', line)
                if m:
                    module = m.group(1) or ""
                    names = [n.strip().split(' as ')[0] for n in m.group(2).split(',')]
                    imports.append(ImportInfo(module, names, i))
        return imports

    def _parse_symbols(self, text: str, file_path: str) -> list[CodeSymbol]:
        """Parse symbols from source code."""
        symbols = []
        try:
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    end = getattr(node, 'end_lineno', node.lineno)
                    symbols.append(CodeSymbol(
                        node.name, 'function', file_path,
                        node.lineno, node.col_offset, end
                    ))
                elif isinstance(node, ast.AsyncFunctionDef):
                    end = getattr(node, 'end_lineno', node.lineno)
                    symbols.append(CodeSymbol(
                        node.name, 'function', file_path,
                        node.lineno, node.col_offset, end
                    ))
                elif isinstance(node, ast.ClassDef):
                    end = getattr(node, 'end_lineno', node.lineno)
                    symbols.append(CodeSymbol(
                        node.name, 'class', file_path,
                        node.lineno, node.col_offset, end
                    ))
        except SyntaxError:
            pass
        return symbols

    def _find_related_files(self, file_path: Path) -> list[str]:
        """Find files related to this one (same module, imports)."""
        related = []
        try:
            ctx = self.get_context(file_path, include_related=False)
            for imp in ctx.imports:
                module_path = self._resolve_module_path(imp.module)
                if module_path and module_path != file_path:
                    related.append(str(module_path))
        except Exception:
            pass
        return related[:10]

    def _resolve_module_path(self, module: str) -> Optional[Path]:
        """Resolve a Python module name to a file path."""
        parts = module.split('.')
        # Check package/__init__.py
        for i in range(len(parts), 0, -1):
            sub = parts[:i]
            dir_path = self.root.joinpath(*sub)
            if dir_path.is_dir() and (dir_path / '__init__.py').exists():
                return dir_path / '__init__.py'
            file_path = self.root.joinpath(*sub).with_suffix('.py')
            if file_path.exists():
                return file_path
        return None


# Tests
if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        # Create test files
        mod = Path(tmp) / "mymodule.py"
        mod.write_text("""
import os
import sys

class MyClass:
    def my_method(self):
        pass

def my_func():
    pass
""")

        engine = CodeContextEngine(Path(tmp))
        ctx = engine.get_context(mod)

        assert len(ctx.imports) == 2, f"Expected 2 imports, got {len(ctx.imports)}"
        assert len(ctx.symbols) >= 2, f"Expected 2+ symbols, got {len(ctx.symbols)}"

        # Check class detection
        classes = [s for s in ctx.symbols if s.kind == 'class']
        assert any(c.name == 'MyClass' for c in classes)

        funcs = [s for s in ctx.symbols if s.kind == 'function']
        assert any(f.name == 'my_func' for f in funcs)

        # Test go_to_definition
        sym = engine.go_to_definition("my_func")
        assert sym is not None
        assert sym.name == "my_func"

        # Test scope
        scope = engine.get_scope(mod, 5)
        assert scope.current_class is not None

        print("✅ code_context.py all tests passed!")
