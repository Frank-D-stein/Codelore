"""Configuration loading for CodeLore."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

import toml
from pydantic import BaseModel, Field


class GenerateConfig(BaseModel):
    languages: Optional[List[str]] = None  # auto-detected if None
    exclude: List[str] = Field(default_factory=lambda: ["tests/", "migrations/", "*.generated.*"])
    max_file_size_kb: int = 100
    parallelism: int = 10


class OutputConfig(BaseModel):
    directory: str = ".lore"
    compass: bool = True


class FreshnessConfig(BaseModel):
    watch: bool = False
    ci_fail_on_stale: bool = True


class QualityConfig(BaseModel):
    critic_pass: bool = True
    min_coverage: float = 0.80


class Config(BaseModel):
    generate: GenerateConfig = Field(default_factory=GenerateConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    freshness: FreshnessConfig = Field(default_factory=FreshnessConfig)
    quality: QualityConfig = Field(default_factory=QualityConfig)


def load_config(root: Path) -> Config:
    """Load configuration from .lore/config.toml, falling back to defaults."""
    config_path = root / ".lore" / "config.toml"
    if config_path.exists():
        data = toml.load(str(config_path))
        return Config(**data)
    return Config()
