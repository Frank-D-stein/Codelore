"""Parallel async Claude API calls for module context generation."""

from __future__ import annotations

import asyncio
import os
from typing import Dict, List, Optional

from tenacity import retry, stop_after_attempt, wait_exponential

from ..crawler import ModuleInfo
from ..analysis.graph import DependencyGraph
from .prompts import GENERATION_SYSTEM_PROMPT, generation_prompt

try:
    import anthropic  # type: ignore[import-untyped]
    _HAS_ANTHROPIC = True
except ImportError:
    _HAS_ANTHROPIC = False

DEFAULT_MODEL = "claude-3-5-haiku-20241022"


class GenerationError(Exception):
    """Raised when context generation fails."""


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    reraise=True,
)
async def _generate_one(
    client: object,
    module: ModuleInfo,
    dependents: List[str],
    dependencies: List[str],
    model: str,
) -> str:
    """Generate context for a single module with retry logic."""
    if not _HAS_ANTHROPIC:
        raise GenerationError("anthropic package is not installed")

    prompt = generation_prompt(module, dependents, dependencies)

    loop = asyncio.get_event_loop()

    def _call() -> str:
        response = client.messages.create(  # type: ignore[union-attr]
            model=model,
            max_tokens=2048,
            system=GENERATION_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text

    return await loop.run_in_executor(None, _call)


async def generate_all(
    modules: List[ModuleInfo],
    graph: DependencyGraph,
    parallelism: int = 10,
    model: str = DEFAULT_MODEL,
    api_key: Optional[str] = None,
) -> Dict[str, str]:
    """
    Generate context drafts for all modules in parallel.

    Args:
        modules: List of modules to generate context for.
        graph: Dependency graph for resolving relationships.
        parallelism: Maximum concurrent API calls.
        model: Claude model to use.
        api_key: Anthropic API key (falls back to ANTHROPIC_API_KEY env var).

    Returns:
        Dict mapping module path string to generated Markdown content.
    """
    if not _HAS_ANTHROPIC:
        raise GenerationError(
            "anthropic package is required for generation. "
            "Install with: pip install anthropic"
        )

    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise GenerationError(
            "ANTHROPIC_API_KEY environment variable is not set. "
            "Set it or pass api_key= to generate context."
        )

    client = anthropic.Anthropic(api_key=key)
    semaphore = asyncio.Semaphore(parallelism)
    results: Dict[str, str] = {}

    async def _bounded(mod: ModuleInfo) -> None:
        async with semaphore:
            mod_key = str(mod.relative_path)
            deps_on = graph.predecessors(mod_key)
            deps = graph.successors(mod_key)
            try:
                draft = await _generate_one(client, mod, deps_on, deps, model)
                results[mod_key] = draft
            except Exception as exc:  # noqa: BLE001
                results[mod_key] = f"<!-- generation failed: {exc} -->"

    await asyncio.gather(*[_bounded(m) for m in modules])
    return results
