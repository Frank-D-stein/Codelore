"""Prompt templates for the CodeLore agent swarm."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import List

from ..crawler import ModuleInfo


def _file_listing(module: ModuleInfo, max_files: int = 20) -> str:
    lines = []
    for fi in module.files[:max_files]:
        lines.append(f"  - {fi.relative_path} ({fi.language}, {fi.line_count} lines)")
    if len(module.files) > max_files:
        lines.append(f"  ... and {len(module.files) - max_files} more files")
    return "\n".join(lines)


def _read_file_contents(module: ModuleInfo, max_total_chars: int = 12000) -> str:
    """Read and concatenate file contents up to a character limit."""
    parts = []
    total = 0
    for fi in module.files:
        if total >= max_total_chars:
            break
        try:
            content = fi.path.read_text(encoding="utf-8", errors="ignore")
            snippet = content[:max_total_chars - total]
            parts.append(f"### {fi.relative_path}\n```{fi.language}\n{snippet}\n```")
            total += len(snippet)
        except OSError:
            pass
    return "\n\n".join(parts)


GENERATION_SYSTEM_PROMPT = """\
You are an expert software engineer analyzing a codebase module to produce structured \
context documentation for AI coding agents.

Your output must be a valid Markdown document with YAML front matter and the following \
sections (use exactly these headings):
- ## What It Does
- ## How to Modify Safely
- ## What Depends On This
- ## Non-Obvious Patterns
- ## Common Mistakes Agents Make Here

Be factual, concise, and specific to the actual code. Do not hallucinate features or \
behavior that are not present in the provided source.
"""


def generation_prompt(
    module: ModuleInfo,
    dependents: List[str],
    dependencies: List[str],
) -> str:
    """Build the user prompt for generating a module's SKILL.md."""
    file_list = _file_listing(module)
    contents = _read_file_contents(module)
    dep_on = "\n".join(f"  - {d}" for d in dependents) or "  (none detected)"
    deps = "\n".join(f"  - {d}" for d in dependencies) or "  (none detected)"

    return f"""\
Analyze the following module and produce a SKILL.md context document.

## Module: `{module.relative_path}`
Primary language: {module.primary_language}
Total lines: {module.total_lines}

### Files
{file_list}

### Modules that depend on this
{dep_on}

### Modules this depends on
{deps}

### Source Code
{contents}

---

Produce a SKILL.md document with this exact YAML front matter:

```yaml
---
name: {module.name}
description: <one-sentence description>
generated: {date.today().isoformat()}
coverage: estimated
---
```

Then include all five required sections.
"""


CRITIC_SYSTEM_PROMPT = """\
You are a senior software engineer performing a factual accuracy review of an AI-generated \
documentation file for a code module.

Your task is to:
1. Compare the documentation against the provided source code.
2. Identify any claims that are inaccurate, misleading, or hallucinated.
3. Produce a corrected version of the documentation that fixes all inaccuracies.

Output ONLY the corrected Markdown document, with no additional commentary.
"""


def critic_prompt(module: ModuleInfo, draft: str) -> str:
    """Build the critic prompt for validating a generated SKILL.md."""
    contents = _read_file_contents(module)
    return f"""\
Review the following AI-generated documentation for `{module.relative_path}`:

## Draft Documentation
{draft}

## Actual Source Code
{contents}

Produce a corrected SKILL.md that fixes any inaccuracies. Keep accurate content unchanged.
"""
