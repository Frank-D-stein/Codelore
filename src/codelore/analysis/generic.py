"""Generic fallback analysis for unsupported languages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

# Patterns that look like imports/includes in various languages
_INCLUDE_PATTERNS = [
    re.compile(r'^\s*#\s*include\s+[<"]([^>"]+)[>"]', re.MULTILINE),   # C/C++
    re.compile(r'^\s*import\s+"([^"]+)"', re.MULTILINE),                # Go
    re.compile(r"^\s*require\s+['\"]([^'\"]+)['\"]", re.MULTILINE),     # Ruby
    re.compile(r"^\s*use\s+([\w:]+)", re.MULTILINE),                    # Rust
]


@dataclass
class GenericFileAnalysis:
    """Minimal analysis result for files in unsupported languages."""
    path: Path
    language: str
    line_count: int = 0
    apparent_imports: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


def analyze_file(path: Path, language: str = "unknown") -> GenericFileAnalysis:
    """Produce a generic file analysis by scanning for common patterns."""
    result = GenericFileAnalysis(path=path, language=language)
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        result.errors.append(f"OSError: {exc}")
        return result

    result.line_count = source.count("\n") + 1

    for pattern in _INCLUDE_PATTERNS:
        for m in pattern.finditer(source):
            result.apparent_imports.append(m.group(1))

    return result
