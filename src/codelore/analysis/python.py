"""Python AST-based import and call graph extraction."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set


@dataclass
class PythonFileAnalysis:
    """Analysis result for a single Python file."""
    path: Path
    imports: List[str] = field(default_factory=list)
    from_imports: List[str] = field(default_factory=list)
    defined_functions: List[str] = field(default_factory=list)
    defined_classes: List[str] = field(default_factory=list)
    called_functions: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


class _ImportVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.imports: List[str] = []
        self.from_imports: List[str] = []
        self.defined_functions: List[str] = []
        self.defined_classes: List[str] = []
        self.called_functions: Set[str] = set()

    def visit_Import(self, node: ast.Import) -> None:  # noqa: N802
        for alias in node.names:
            self.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:  # noqa: N802
        module = node.module or ""
        for alias in node.names:
            self.from_imports.append(f"{module}.{alias.name}" if module else alias.name)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self.defined_functions.append(node.name)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # noqa: N802
        self.defined_classes.append(node.name)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802
        if isinstance(node.func, ast.Name):
            self.called_functions.add(node.func.id)
        elif isinstance(node.func, ast.Attribute):
            self.called_functions.add(node.func.attr)
        self.generic_visit(node)


def analyze_file(path: Path) -> PythonFileAnalysis:
    """Analyze a single Python file and extract structural information."""
    result = PythonFileAnalysis(path=path)
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        result.errors.append(f"SyntaxError: {exc}")
        return result
    except OSError as exc:
        result.errors.append(f"OSError: {exc}")
        return result

    visitor = _ImportVisitor()
    visitor.visit(tree)

    result.imports = visitor.imports
    result.from_imports = visitor.from_imports
    result.defined_functions = visitor.defined_functions
    result.defined_classes = visitor.defined_classes
    result.called_functions = list(visitor.called_functions)
    return result


def analyze_module(python_files: List[Path]) -> Dict[str, PythonFileAnalysis]:
    """Analyze a collection of Python files."""
    results: Dict[str, PythonFileAnalysis] = {}
    for path in python_files:
        analysis = analyze_file(path)
        results[str(path)] = analysis
    return results
