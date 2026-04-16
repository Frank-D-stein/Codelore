"""Directory walking and file inventory for CodeLore."""

from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from .config import Config

# Directories to always skip
ALWAYS_SKIP_DIRS: Set[str] = {
    ".git", ".svn", ".hg", "node_modules", "__pycache__", ".venv", "venv",
    ".env", "dist", "build", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".lore",
}

LANGUAGE_EXTENSIONS: Dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".jsx": "javascript",
    ".tsx": "typescript",
    ".go": "go",
    ".rb": "ruby",
    ".rs": "rust",
    ".java": "java",
    ".c": "c",
    ".cpp": "cpp",
    ".h": "c",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".php": "php",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".sh": "bash",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".json": "json",
    ".md": "markdown",
}


@dataclass
class FileInfo:
    """Information about a single file in the repository."""
    path: Path
    relative_path: Path
    language: str
    size_bytes: int
    line_count: int = 0


@dataclass
class ModuleInfo:
    """Information about a module/directory."""
    path: Path
    relative_path: Path
    files: List[FileInfo] = field(default_factory=list)
    name: str = ""

    def __post_init__(self) -> None:
        if not self.relative_path.parts:
            self.name = "root"
        else:
            self.name = self.relative_path.name or self.relative_path.parts[0]

    @property
    def primary_language(self) -> str:
        """Determine the dominant language in this module."""
        counts: Dict[str, int] = {}
        for f in self.files:
            counts[f.language] = counts.get(f.language, 0) + 1
        if not counts:
            return "unknown"
        return max(counts, key=lambda k: counts[k])

    @property
    def total_lines(self) -> int:
        return sum(f.line_count for f in self.files)


def _matches_exclude(relative: Path, exclude_patterns: List[str]) -> bool:
    """Check if a path matches any exclusion pattern."""
    path_str = str(relative)
    for pattern in exclude_patterns:
        if fnmatch.fnmatch(path_str, pattern):
            return True
        if fnmatch.fnmatch(relative.name, pattern):
            return True
        # Check if any component matches a directory pattern like "tests/"
        if pattern.endswith("/"):
            dir_name = pattern.rstrip("/")
            if dir_name in relative.parts:
                return True
    return False


def _count_lines(path: Path) -> int:
    """Count lines in a file, returning 0 on read errors."""
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


def crawl(root: Path, config: Config, target: Optional[Path] = None) -> List[ModuleInfo]:
    """
    Walk the directory tree and build a list of ModuleInfo objects.

    Args:
        root: Repository root directory.
        config: CodeLore configuration.
        target: Optional subdirectory to restrict crawling to.

    Returns:
        List of ModuleInfo, one per discovered directory containing source files.
    """
    start = target if target else root
    max_bytes = config.generate.max_file_size_kb * 1024
    exclude = config.generate.exclude
    allowed_languages = set(config.generate.languages) if config.generate.languages else None

    # Map directory -> list of files
    dir_files: Dict[Path, List[FileInfo]] = {}

    for dirpath, dirnames, filenames in os.walk(start):
        current = Path(dirpath)
        # Filter out always-skipped directories in-place so os.walk won't descend
        dirnames[:] = [
            d for d in dirnames
            if d not in ALWAYS_SKIP_DIRS
            and not _matches_exclude(current.relative_to(root) / d, exclude)
        ]

        for fname in filenames:
            fpath = current / fname
            try:
                rel = fpath.relative_to(root)
            except ValueError:
                continue

            if _matches_exclude(rel, exclude):
                continue

            ext = fpath.suffix.lower()
            lang = LANGUAGE_EXTENSIONS.get(ext, "unknown")
            if lang == "unknown":
                continue
            if allowed_languages and lang not in allowed_languages:
                continue

            try:
                size = fpath.stat().st_size
            except OSError:
                continue
            if size > max_bytes:
                continue

            lines = _count_lines(fpath)
            fi = FileInfo(
                path=fpath,
                relative_path=rel,
                language=lang,
                size_bytes=size,
                line_count=lines,
            )
            dir_files.setdefault(current, []).append(fi)

    modules = []
    for dir_path, files in dir_files.items():
        if not files:
            continue
        try:
            rel = dir_path.relative_to(root)
        except ValueError:
            rel = Path(dir_path.name)
        mi = ModuleInfo(path=dir_path, relative_path=rel, files=files)
        modules.append(mi)

    return modules
