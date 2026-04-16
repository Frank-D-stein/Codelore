"""TypeScript/JavaScript analysis using tree-sitter (with graceful fallback)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List


@dataclass
class TSFileAnalysis:
    """Analysis result for a TypeScript/JavaScript file."""
    path: Path
    imports: List[str] = field(default_factory=list)
    exports: List[str] = field(default_factory=list)
    defined_functions: List[str] = field(default_factory=list)
    defined_classes: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


# Regex-based fallback patterns (used when tree-sitter is unavailable)
_IMPORT_RE = re.compile(
    r"""(?:import\s+(?:[^'"]+?\s+from\s+)?['"]([^'"]+)['"]|require\s*\(\s*['"]([^'"]+)['"]\s*\))""",
    re.MULTILINE,
)
_EXPORT_FUNC_RE = re.compile(r"export\s+(?:default\s+)?(?:async\s+)?function\s+(\w+)", re.MULTILINE)
_EXPORT_CLASS_RE = re.compile(r"export\s+(?:default\s+)?class\s+(\w+)", re.MULTILINE)
_EXPORT_CONST_RE = re.compile(r"export\s+(?:const|let|var)\s+(\w+)", re.MULTILINE)
_FUNC_RE = re.compile(r"(?:async\s+)?function\s+(\w+)\s*\(", re.MULTILINE)
_CLASS_RE = re.compile(r"class\s+(\w+)", re.MULTILINE)


def _analyze_with_regex(path: Path, source: str) -> TSFileAnalysis:
    """Fallback regex-based analysis for TypeScript/JavaScript files."""
    result = TSFileAnalysis(path=path)

    for m in _IMPORT_RE.finditer(source):
        mod = m.group(1) or m.group(2)
        if mod:
            result.imports.append(mod)

    for m in _EXPORT_FUNC_RE.finditer(source):
        result.exports.append(m.group(1))
        result.defined_functions.append(m.group(1))

    for m in _EXPORT_CLASS_RE.finditer(source):
        result.exports.append(m.group(1))
        result.defined_classes.append(m.group(1))

    for m in _EXPORT_CONST_RE.finditer(source):
        result.exports.append(m.group(1))

    for m in _FUNC_RE.finditer(source):
        name = m.group(1)
        if name not in result.defined_functions:
            result.defined_functions.append(name)

    for m in _CLASS_RE.finditer(source):
        name = m.group(1)
        if name not in result.defined_classes:
            result.defined_classes.append(name)

    return result


def analyze_file(path: Path) -> TSFileAnalysis:
    """Analyze a single TypeScript/JavaScript file."""
    result = TSFileAnalysis(path=path)
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        result.errors.append(f"OSError: {exc}")
        return result

    # Try tree-sitter first, fall back to regex
    try:
        import tree_sitter_javascript  # type: ignore[import-untyped]
        import tree_sitter_typescript  # type: ignore[import-untyped]
        from tree_sitter import Language, Parser  # type: ignore[import-untyped]

        suffix = path.suffix.lower()
        if suffix in (".ts", ".tsx"):
            lang = Language(tree_sitter_typescript.language_typescript())
        else:
            lang = Language(tree_sitter_javascript.language())

        parser = Parser(lang)
        tree = parser.parse(source.encode("utf-8"))
        result = _extract_from_tree(path, tree, source)
    except Exception:  # noqa: BLE001 - tree-sitter may not be installed/usable
        result = _analyze_with_regex(path, source)

    return result


def _extract_from_tree(path: Path, tree: object, source: str) -> TSFileAnalysis:
    """Extract information from a tree-sitter parse tree."""
    # This is a simplified extraction; a full implementation would
    # use tree-sitter queries for precise extraction.
    # Fall back to regex as the tree-sitter bindings API varies by version.
    return _analyze_with_regex(path, source)
