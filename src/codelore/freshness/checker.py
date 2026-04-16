"""Hash-based staleness detection for CodeLore context files."""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import List

from ..crawler import ModuleInfo
from ..generation.writer import _hash_module


@dataclass
class StalenessResult:
    """Result of a staleness check for a single module."""
    module_key: str
    is_stale: bool
    reason: str = ""


def check_staleness(
    modules: List[ModuleInfo],
    db_path: Path,
) -> List[StalenessResult]:
    """
    Check whether any modules have changed since context was last generated.

    Args:
        modules: List of modules to check.
        db_path: Path to the SQLite index database.

    Returns:
        List of StalenessResult, one per module.
    """
    results: List[StalenessResult] = []

    if not db_path.exists():
        # No database means nothing has been generated yet
        for mod in modules:
            results.append(StalenessResult(
                module_key=str(mod.relative_path),
                is_stale=True,
                reason="No context database found — run `codelore generate` first.",
            ))
        return results

    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()

    # Ensure table exists
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS context_files (
            module_key TEXT PRIMARY KEY,
            output_path TEXT NOT NULL,
            source_hash TEXT NOT NULL,
            generated_date TEXT NOT NULL
        )
        """
    )

    for mod in modules:
        mod_key = str(mod.relative_path)
        row = cursor.execute(
            "SELECT source_hash FROM context_files WHERE module_key = ?",
            (mod_key,),
        ).fetchone()

        if row is None:
            results.append(StalenessResult(
                module_key=mod_key,
                is_stale=True,
                reason=f"Module '{mod_key}' has no generated context — needs generation.",
            ))
            continue

        stored_hash = row[0]
        current_hash = _hash_module(mod)

        if current_hash != stored_hash:
            results.append(StalenessResult(
                module_key=mod_key,
                is_stale=True,
                reason=f"Module '{mod_key}' has changed since last generation.",
            ))
        else:
            results.append(StalenessResult(
                module_key=mod_key,
                is_stale=False,
            ))

    conn.close()
    return results


def get_stale_modules(
    modules: List[ModuleInfo],
    db_path: Path,
) -> List[ModuleInfo]:
    """Return only the modules that have changed and need regeneration."""
    results = check_staleness(modules, db_path)
    stale_keys = {r.module_key for r in results if r.is_stale}
    return [m for m in modules if str(m.relative_path) in stale_keys]
