"""CLI entrypoint for CodeLore using Typer."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from .config import load_config
from .crawler import crawl

app = typer.Typer(
    name="codelore",
    help=(
        "CodeLore: Crawl any codebase and auto-generate structured context files "
        "that give AI agents the tribal knowledge they need."
    ),
    add_completion=False,
)

console = Console()


def _get_db_path(lore_dir: Path) -> Path:
    return lore_dir / "index.db"


@app.command()
def generate(
    target: Optional[str] = typer.Argument(
        None,
        help="Path to a specific module/directory to generate context for. "
             "Defaults to the entire repository.",
    ),
    repo_root: Optional[str] = typer.Option(
        None, "--root", "-r",
        help="Repository root directory. Defaults to current working directory.",
    ),
    no_critic: bool = typer.Option(
        False, "--no-critic",
        help="Skip the critic/validation pass.",
    ),
    model: str = typer.Option(
        "claude-3-5-haiku-20241022", "--model", "-m",
        help="Claude model to use for generation.",
    ),
) -> None:
    """Generate context files for the repository (or a specific module)."""
    from .analysis.graph import build_graph
    from .generation.critic import validate_all
    from .generation.swarm import generate_all
    from .generation.writer import write_context_files

    root = Path(repo_root) if repo_root else Path.cwd()
    config = load_config(root)
    lore_dir = root / config.output.directory
    db_path = _get_db_path(lore_dir)

    target_path = (root / target) if target else None

    console.print(f"[bold green]CodeLore[/bold green] — analyzing [cyan]{root}[/cyan]")

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        task = progress.add_task("Crawling repository...", total=None)
        modules = crawl(root, config, target=target_path)
        progress.update(task, description=f"Found {len(modules)} modules.")

        task2 = progress.add_task("Building dependency graph...", total=None)
        graph = build_graph(modules)
        progress.update(task2, description=f"Graph built: {len(graph.edges)} edges.")

    if not modules:
        console.print("[yellow]No source files found. Nothing to generate.[/yellow]")
        raise typer.Exit(0)

    console.print(f"Generating context for [bold]{len(modules)}[/bold] modules...")

    try:
        drafts = asyncio.run(
            generate_all(
                modules,
                graph,
                parallelism=config.generate.parallelism,
                model=model,
            )
        )
    except Exception as exc:
        console.print(f"[red]Generation failed:[/red] {exc}")
        raise typer.Exit(1) from exc

    final = drafts
    if config.quality.critic_pass and not no_critic:
        console.print("Running critic/validation pass...")
        modules_by_key = {str(m.relative_path): m for m in modules}
        try:
            final = asyncio.run(
                validate_all(
                    modules_by_key,
                    drafts,
                    parallelism=config.generate.parallelism,
                    model=model,
                )
            )
        except Exception as exc:
            console.print(f"[yellow]Critic pass failed (using drafts):[/yellow] {exc}")
            final = drafts

    written = write_context_files(modules, final, lore_dir, db_path)

    console.print(f"[bold green]✓[/bold green] Wrote {len(written)} context files to [cyan]{lore_dir}[/cyan]")


@app.command()
def check(
    repo_root: Optional[str] = typer.Option(
        None, "--root", "-r",
        help="Repository root directory.",
    ),
) -> None:
    """Check whether context files are up to date. Exits non-zero if stale."""
    from .freshness.checker import check_staleness

    root = Path(repo_root) if repo_root else Path.cwd()
    config = load_config(root)
    lore_dir = root / config.output.directory
    db_path = _get_db_path(lore_dir)

    modules = crawl(root, config)
    results = check_staleness(modules, db_path)

    stale = [r for r in results if r.is_stale]

    if not stale:
        console.print("[bold green]✓[/bold green] All context files are up to date.")
        raise typer.Exit(0)

    console.print(f"[bold red]✗[/bold red] {len(stale)} module(s) have stale context:")
    for r in stale:
        console.print(f"  [yellow]{r.module_key}[/yellow]: {r.reason}")

    if config.freshness.ci_fail_on_stale:
        raise typer.Exit(1)


@app.command()
def refresh(
    repo_root: Optional[str] = typer.Option(
        None, "--root", "-r",
        help="Repository root directory.",
    ),
    model: str = typer.Option(
        "claude-3-5-haiku-20241022", "--model", "-m",
        help="Claude model to use.",
    ),
) -> None:
    """Refresh stale context files only."""
    from .analysis.graph import build_graph
    from .freshness.checker import get_stale_modules
    from .generation.swarm import generate_all
    from .generation.writer import write_context_files

    root = Path(repo_root) if repo_root else Path.cwd()
    config = load_config(root)
    lore_dir = root / config.output.directory
    db_path = _get_db_path(lore_dir)

    all_modules = crawl(root, config)
    stale = get_stale_modules(all_modules, db_path)

    if not stale:
        console.print("[bold green]✓[/bold green] All context files are up to date. Nothing to refresh.")
        raise typer.Exit(0)

    console.print(f"Refreshing [bold]{len(stale)}[/bold] stale module(s)...")

    graph = build_graph(all_modules)

    try:
        drafts = asyncio.run(
            generate_all(stale, graph, parallelism=config.generate.parallelism, model=model)
        )
    except Exception as exc:
        console.print(f"[red]Refresh failed:[/red] {exc}")
        raise typer.Exit(1) from exc

    written = write_context_files(stale, drafts, lore_dir, db_path)
    console.print(f"[bold green]✓[/bold green] Refreshed {len(written)} context files.")


@app.command(name="map")
def dependency_map(
    repo_root: Optional[str] = typer.Option(
        None, "--root", "-r",
        help="Repository root directory.",
    ),
) -> None:
    """Print an ASCII dependency graph to stdout."""
    from .analysis.graph import build_graph

    root = Path(repo_root) if repo_root else Path.cwd()
    config = load_config(root)

    modules = crawl(root, config)
    graph = build_graph(modules)

    if not graph.edges:
        console.print("[yellow]No dependencies detected.[/yellow]")
        raise typer.Exit(0)

    console.print("[bold]Dependency Map[/bold]")
    console.print(graph.to_ascii())


if __name__ == "__main__":
    app()
