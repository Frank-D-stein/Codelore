"""Write SKILL.md files to the .lore/ directory."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Dict, List

from pydantic import BaseModel, Field

from ..crawler import ModuleInfo


class ContextFileMeta(BaseModel):
    """Pydantic model for validating context file metadata."""
    module_key: str
    output_path: str
    source_hash: str
    generated_date: str = Field(default_factory=lambda: date.today().isoformat())


def _hash_module(module: ModuleInfo) -> str:
    """Compute a SHA-256 hash of all file contents in a module."""
    h = hashlib.sha256()
    for fi in sorted(module.files, key=lambda f: str(f.path)):
        try:
            h.update(fi.path.read_bytes())
        except OSError:
            pass
    return h.hexdigest()


def write_context_files(
    modules: List[ModuleInfo],
    contents: Dict[str, str],
    output_dir: Path,
    db_path: Path,
) -> List[Path]:
    """
    Write generated context to SKILL.md files in output_dir/.lore/.

    Args:
        modules: List of analyzed modules.
        contents: Map of module path key -> Markdown content.
        output_dir: Repository root (SKILL.md files go under output_dir/.lore/).
        db_path: Path to the SQLite index database.

    Returns:
        List of paths to written files.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []

    # Open (or create) the SQLite index
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS context_files (
            module_key TEXT PRIMARY KEY,
            output_path TEXT NOT NULL,
            source_hash TEXT NOT NULL,
            generated_date TEXT NOT NULL
        )
        """
    )
    conn.commit()

    module_map = {str(m.relative_path): m for m in modules}

    for mod_key, content in contents.items():
        module = module_map.get(mod_key)
        if module is None:
            continue

        # Determine output path: .lore/<module-path>/SKILL.md
        skill_dir = output_dir / str(module.relative_path)
        skill_dir.mkdir(parents=True, exist_ok=True)
        skill_path = skill_dir / "SKILL.md"

        # Write the file
        skill_path.write_text(content, encoding="utf-8")
        written.append(skill_path)

        source_hash = _hash_module(module)
        meta = ContextFileMeta(
            module_key=mod_key,
            output_path=str(skill_path),
            source_hash=source_hash,
        )

        conn.execute(
            """
            INSERT OR REPLACE INTO context_files
            (module_key, output_path, source_hash, generated_date)
            VALUES (?, ?, ?, ?)
            """,
            (meta.module_key, meta.output_path, meta.source_hash, meta.generated_date),
        )
        conn.commit()

    conn.close()
    return written
