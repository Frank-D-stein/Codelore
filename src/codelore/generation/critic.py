"""Validation/critic pass for generated context documents."""

from __future__ import annotations

import asyncio
import os
from typing import Dict, Optional

from tenacity import retry, stop_after_attempt, wait_exponential

from ..crawler import ModuleInfo
from .prompts import CRITIC_SYSTEM_PROMPT, critic_prompt
from .swarm import DEFAULT_MODEL, GenerationError, _HAS_ANTHROPIC


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=1, min=2, max=20),
    reraise=True,
)
async def _validate_one(
    client: object,
    module: ModuleInfo,
    draft: str,
    model: str,
) -> str:
    """Run the critic pass for a single module."""
    prompt = critic_prompt(module, draft)
    loop = asyncio.get_event_loop()

    def _call() -> str:
        response = client.messages.create(  # type: ignore[union-attr]
            model=model,
            max_tokens=2048,
            system=CRITIC_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text

    return await loop.run_in_executor(None, _call)


async def validate_all(
    modules_by_key: Dict[str, ModuleInfo],
    drafts: Dict[str, str],
    parallelism: int = 10,
    model: str = DEFAULT_MODEL,
    api_key: Optional[str] = None,
) -> Dict[str, str]:
    """
    Run the critic pass on all generated drafts in parallel.

    Args:
        modules_by_key: Map of module path string -> ModuleInfo.
        drafts: Map of module path string -> generated Markdown draft.
        parallelism: Maximum concurrent API calls.
        model: Claude model to use.
        api_key: Anthropic API key.

    Returns:
        Dict mapping module path string to validated Markdown content.
    """
    if not _HAS_ANTHROPIC:
        raise GenerationError(
            "anthropic package is required for the critic pass."
        )

    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise GenerationError("ANTHROPIC_API_KEY environment variable is not set.")

    client = __import__("anthropic").Anthropic(api_key=key)
    semaphore = asyncio.Semaphore(parallelism)
    results: Dict[str, str] = {}

    async def _bounded(mod_key: str) -> None:
        async with semaphore:
            module = modules_by_key.get(mod_key)
            draft = drafts.get(mod_key, "")
            if module is None or not draft or draft.startswith("<!-- generation failed"):
                results[mod_key] = draft
                return
            try:
                validated = await _validate_one(client, module, draft, model)
                results[mod_key] = validated
            except Exception as exc:  # noqa: BLE001
                # Keep the original draft if critic fails
                results[mod_key] = draft

    await asyncio.gather(*[_bounded(k) for k in drafts])
    return results
