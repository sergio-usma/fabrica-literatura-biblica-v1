"""
INNOVALABS — Fábrica de Literatura Bíblica v4.0
Python App Entry Point

Usage:
  python -m app.main serve       # Start dashboard + scheduler
  python -m app.main run         # Run one pipeline cycle now
  python -m app.main status      # Print current status
  python -m app.main bible       # Show current Bible position
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import typer
import uvicorn

from app.config.settings import settings
from app.utils.logger import get_logger

log = get_logger("main", settings.logs_dir)

cli = typer.Typer(
    name="innovalabs",
    help="INNOVALABS — Fábrica de Literatura Bíblica v4.0",
    add_completion=False,
)


@cli.command()
def serve(
    host: str = typer.Option(settings.dashboard_host, help="Dashboard host"),
    port: int = typer.Option(settings.dashboard_port, help="Dashboard port"),
    reload: bool = typer.Option(False, help="Hot reload (dev mode)"),
    schedule: bool = typer.Option(True, help="Enable cron scheduler"),
):
    """Start the dashboard server (+ optional scheduler)."""
    if schedule:
        _start_scheduler_in_background()

    log.info(f"Starting dashboard at http://{host}:{port}")
    uvicorn.run(
        "app.dashboard.server:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )


@cli.command()
def run():
    """Run one full pipeline cycle immediately."""
    from app.core.pipeline import PipelineOrchestrator
    orch = PipelineOrchestrator()
    story = asyncio.run(orch.run_once())
    if story:
        log.info(f"Done: '{story.titulo}' → {story.path_archivo}")
    else:
        log.error("Pipeline returned no story")
        sys.exit(1)


@cli.command()
def status():
    """Print current system status."""
    from app.core.bible import BibleClient, BIBLE_BOOKS
    from app.core.memory import StoryMemoryManager
    from rich.table import Table
    from rich.console import Console

    c = Console()
    bible = BibleClient()
    bs = bible.state_manager.current
    mem = StoryMemoryManager()

    book = BIBLE_BOOKS[bs.book_index][0] if bs.book_index < len(BIBLE_BOOKS) else "?"
    c.print(f"\n[bold yellow]INNOVALABS — Estado del Sistema[/]\n")
    c.print(f"  Posición bíblica: [green]{book} {bs.chapter}:{bs.verse_start}[/]")
    c.print(f"  Total generadas:  [green]{bs.total_generated}[/]")
    c.print(f"  Memoria narrativa:[green]{len(mem.recent)} historias[/]")

    stories = list(settings.historias_dir.glob("Historia_*.md"))
    c.print(f"  Historias en disco:[green]{len(stories)}[/]")

    t = Table("Ajuste", "Valor")
    t.add_row("Ollama URLs", settings.ollama_urls)
    t.add_row("Strategist", settings.model_strategist)
    t.add_row("Architect",  settings.model_architect)
    t.add_row("Writer",     settings.model_writer)
    t.add_row("Editor",     settings.model_editor)
    t.add_row("Sheets configurado", str(bool(settings.gsheets_spreadsheet_id)))
    c.print(t)


@cli.command()
def bible():
    """Show and advance Bible state."""
    from app.core.bible import BibleClient, BIBLE_BOOKS
    client = BibleClient()
    bs = client.state_manager.current
    book, chapters = BIBLE_BOOKS[bs.book_index]
    print(f"Current: {book} {bs.chapter}:{bs.verse_start} (book {bs.book_index+1}/{len(BIBLE_BOOKS)})")
    print(f"Total generated: {bs.total_generated}")


def _start_scheduler_in_background():
    """Starts APScheduler in a background thread to trigger pipeline every N hours."""
    from apscheduler.schedulers.background import BackgroundScheduler
    from app.core.pipeline import PipelineOrchestrator

    interval_h = settings.pipeline_interval_hours
    log.info(f"Scheduler enabled — pipeline every {interval_h}h")

    orch = PipelineOrchestrator()

    scheduler = BackgroundScheduler()
    scheduler.add_job(
        lambda: asyncio.run(orch.run_once()),
        "interval",
        hours=interval_h,
        id="pipeline",
    )
    scheduler.start()


if __name__ == "__main__":
    cli()
