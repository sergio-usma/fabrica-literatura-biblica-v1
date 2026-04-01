"""Main pipeline orchestrator — assembles all agents into a story run."""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.agents.architect import ArchitectAgent
from app.agents.editor import EditorAgent
from app.agents.strategist import StrategistAgent
from app.agents.writer import WriterAgent
from app.config.settings import settings
from app.core.bible import BibleClient
from app.core.memory import StoryMemoryManager
from app.core.story import Blueprint, QueueRow, QueueStatus, Story
from app.integrations.drive import DriveClient
from app.integrations.ollama import OllamaPool
from app.integrations.sheets import SheetsClient
from app.utils.logger import get_logger

log = get_logger(__name__, settings.logs_dir)

# Event hook type for dashboard WebSocket broadcasting
EventCallback = Callable[[str, Dict[str, Any]], None]


class PipelineOrchestrator:
    """
    Runs the full INNOVALABS pipeline:
    Bible → Strategist → Architect → Writer → Editor → Save → Upload
    """

    def __init__(self) -> None:
        self.pool = OllamaPool()
        self.bible = BibleClient()
        self.memory = StoryMemoryManager()
        self.sheets = SheetsClient()
        self.drive = DriveClient()

        self.strategist = StrategistAgent(self.pool)
        self.architect = ArchitectAgent(self.pool)
        self.writer = WriterAgent(self.pool)
        self.editor = EditorAgent(self.pool)

        self._running = False
        self._event_callbacks: List[EventCallback] = []
        self._last_run_stats: Dict[str, Any] = {}

    # ── Event bus ────────────────────────────────────────────────────────────

    def on_event(self, callback: EventCallback) -> None:
        self._event_callbacks.append(callback)

    def _emit(self, event: str, data: Dict[str, Any]) -> None:
        for cb in self._event_callbacks:
            try:
                cb(event, data)
            except Exception as e:
                log.warning(f"Event callback error: {e}")

    # ── Status ────────────────────────────────────────────────────────────────

    @property
    def is_running(self) -> bool:
        return self._running

    def agents_status(self) -> List[Dict[str, Any]]:
        return [
            self.strategist.to_dict(),
            self.architect.to_dict(),
            self.writer.to_dict(),
            self.editor.to_dict(),
        ]

    # ── Main entry ────────────────────────────────────────────────────────────

    async def run_once(self) -> Optional[Story]:
        if self._running:
            log.warning("Pipeline already running — skipping")
            return None

        self._running = True
        story_id = f"B-{int(time.time() * 1000)}"
        t0 = time.perf_counter()

        try:
            self._emit("pipeline_start", {"story_id": story_id})
            log.info(f"━━━ Pipeline START — {story_id} ━━━")

            # 1. Check Google Sheets for PENDING work
            if self.sheets.is_configured():
                await self._handle_queue(story_id)

            # 2. Fetch Bible passage
            self._emit("phase", {"phase": "bible", "story_id": story_id})
            passage = await self.bible.fetch_passage()

            # 3. Strategist
            self._emit("phase", {"phase": "strategist", "story_id": story_id})
            memory_ctx = self.memory.context_summary()
            strategy = await self.strategist.analyze(passage, memory_ctx)
            self._emit("agent_done", {"agent": "strategist", "moraleja": strategy.moraleja})

            # 4. Architect
            self._emit("phase", {"phase": "architect", "story_id": story_id})
            blueprint = await self.architect.build_blueprint(strategy)
            self._emit("agent_done", {"agent": "architect", "titulo": blueprint.titulo_obra})

            # Update Sheets status → PROCESSING
            row_id = await self._ensure_queue_row(story_id, passage, strategy)
            if row_id and self.sheets.is_configured():
                self.sheets.update_row_status(row_id, QueueStatus.PROCESSING)

            # 5. Writer (chunked)
            self._emit("phase", {"phase": "writer", "story_id": story_id})
            blueprint = await self.writer.write_chunks(blueprint, strategy)
            self._emit("agent_done", {"agent": "writer", "chapters": len(blueprint.capitulos)})

            # 6. Assemble raw story
            raw_story = self._assemble_story(blueprint, strategy, passage)

            # 7. Editor
            self._emit("phase", {"phase": "editor", "story_id": story_id})
            edited_story = await self.editor.edit(raw_story)
            self._emit("agent_done", {"agent": "editor"})

            # 8. Build Story object + write to disk
            story = Story(
                id=story_id,
                referencia=passage.referencia,
                moraleja=strategy.moraleja,
                escenario=f"{strategy.escenario.lugar}, {strategy.escenario.epoca}",
                personajes=[p.nombre for p in strategy.personajes],
                temas=[strategy.tema_central],
                titulo=blueprint.titulo_obra,
                prosa_completa=edited_story,
                blueprint=blueprint,
                strategy=strategy,
            )

            path = await self._save_story(story, blueprint, strategy, passage)
            story.path_archivo = str(path)
            story.status = QueueStatus.COMPLETED

            # 9. Upload to Drive
            self._emit("phase", {"phase": "drive", "story_id": story_id})
            drive_url = self.drive.upload_story(path)
            self._emit("drive_done", {"url": drive_url or ""})

            # 10. Update Sheets → COMPLETED
            if row_id and self.sheets.is_configured():
                self.sheets.update_row_status(
                    row_id,
                    QueueStatus.COMPLETED,
                    path_archivo=str(path),
                    moraleja=strategy.moraleja,
                )

            # 11. Update narrative memory
            self.memory.add(story)
            self.bible.state_manager.advance()

            elapsed = time.perf_counter() - t0
            self._last_run_stats = {
                "story_id": story_id,
                "titulo": blueprint.titulo_obra,
                "referencia": passage.referencia,
                "elapsed_s": round(elapsed),
                "chars": len(edited_story),
            }

            self._emit("pipeline_done", self._last_run_stats)
            log.info(
                f"━━━ Pipeline DONE — '{blueprint.titulo_obra}' "
                f"({elapsed:.0f}s, {len(edited_story):,} chars) ━━━"
            )
            return story

        except Exception as e:
            log.error(f"Pipeline ERROR: {e}", exc_info=True)
            self._emit("pipeline_error", {"story_id": story_id, "error": str(e)})
            if self.sheets.is_configured():
                try:
                    self.sheets.update_row_status(
                        story_id, QueueStatus.FAILED, error_log=str(e)
                    )
                except Exception:
                    pass
            return None

        finally:
            self._running = False

    # ── Helpers ───────────────────────────────────────────────────────────────

    async def _handle_queue(self, story_id: str) -> None:
        rows = self.sheets.get_all_rows()
        processing = [r for r in rows if r.estado == QueueStatus.PROCESSING]
        for stuck in processing:
            log.warning(f"Resetting stuck PROCESSING row {stuck.id}")
            self.sheets.update_row_status(stuck.id, QueueStatus.PENDING)

    async def _ensure_queue_row(self, story_id: str, passage, strategy) -> Optional[str]:
        """Add a new PENDING row to Sheets before processing."""
        if not self.sheets.is_configured():
            return None
        try:
            row = QueueRow(
                id=story_id,
                fecha=datetime.now().strftime("%Y-%m-%d %H:%M"),
                tema=strategy.tema_central,
                contexto=passage.referencia,
                estado=QueueStatus.PENDING,
                moraleja=strategy.moraleja,
            )
            self.sheets.append_row(row)
            return story_id
        except Exception as e:
            log.warning(f"Could not write queue row: {e}")
            return None

    def _assemble_story(self, blueprint: Blueprint, strategy, passage) -> str:
        """Combine all chapter prose into a single markdown document."""
        lines = [
            f"---",
            f"id: {blueprint.titulo_obra}",
            f"referencia: {passage.referencia}",
            f"traduccion: {passage.translation}",
            f"moraleja: {strategy.moraleja}",
            f"escenario: {strategy.escenario.lugar}, {strategy.escenario.epoca}",
            f"tono: {strategy.tono}",
            f"tema: {strategy.tema_central}",
            f"compatible_comic: {str(blueprint.compatible_comic).lower()}",
            f"compatible_tts: {str(blueprint.compatible_tts).lower()}",
            f"compatible_sd: {str(blueprint.compatible_sd).lower()}",
            f"---",
            "",
            f"# {blueprint.titulo_obra}",
        ]
        if blueprint.subtitulo:
            lines.append(f"### {blueprint.subtitulo}")
        lines.append("")
        lines.append(f"> *{strategy.premisa_ggm}*")
        lines.append("")

        for cap in blueprint.capitulos:
            lines.append(f"## Capítulo {cap.numero}: {cap.titulo}")
            lines.append("")
            if cap.prosa:
                lines.append(cap.prosa)
            else:
                lines.append(f"*{cap.sinopsis}*")
            lines.append("")

        # Comic scene catalogue
        lines.append("---")
        lines.append("## Catálogo de Escenas (Comic / Storyboard)")
        lines.append("")
        for cap in blueprint.capitulos:
            for esc in cap.escenas:
                lines.append(f"### Escena {esc.numero_escena} — Cap. {cap.numero}")
                lines.append(f"- **Lugar:** {esc.lugar}")
                lines.append(f"- **Personajes:** {', '.join(esc.personajes)}")
                lines.append(f"- **Acción:** {esc.accion}")
                lines.append(f"- **Atmósfera:** {esc.atmosfera}")
                lines.append(f"- **Prompt SD:** `{esc.prompt_imagen}`")
                lines.append("")

        # Character sheet
        if blueprint.ficha_personajes:
            lines.append("---")
            lines.append("## Ficha de Personajes")
            lines.append("")
            lines.append(f"```json\n{json.dumps(blueprint.ficha_personajes, indent=2, ensure_ascii=False)}\n```")
            lines.append("")

        return "\n".join(lines)

    async def _save_story(self, story: Story, blueprint: Blueprint, strategy, passage) -> Path:
        raw = self._assemble_story(blueprint, strategy, passage)
        path = settings.historias_dir / f"Historia_{story.id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(raw, encoding="utf-8")
        log.info(f"Story saved → {path}")
        return path
