"""Escritor GGM — generates prose in chunks (Jetson VRAM-safe)."""
from __future__ import annotations

import json
from typing import List

from app.agents.base import BaseAgent
from app.config.prompts import WRITER_SYSTEM, WRITER_USER
from app.config.settings import settings
from app.core.story import Blueprint, Capitulo, NarrativeStrategy
from app.integrations.ollama import OllamaPool
from app.utils.logger import get_logger

log = get_logger(__name__, settings.logs_dir)


class WriterAgent(BaseAgent):
    agent_id = "ollama-0"
    display_name = "Escritor"
    model = settings.model_writer
    sprite_id = "writer"
    color_hex = "#8e44ad"

    def __init__(self, pool: OllamaPool) -> None:
        super().__init__(pool)

    async def write_chunks(
        self,
        blueprint: Blueprint,
        strategy: NarrativeStrategy,
    ) -> Blueprint:
        """Write all chapters in chunks of `writer_chunk_size`."""
        chunk_size = settings.writer_chunk_size
        chapters = blueprint.capitulos
        total = len(chapters)

        log.info(
            f"[Writer] Writing {total} chapters in chunks of {chunk_size} "
            f"using {self.model}"
        )

        escenario_str = (
            f"{strategy.escenario.lugar}, {strategy.escenario.epoca}. "
            f"{strategy.escenario.atmosfera}"
        )

        for start in range(0, total, chunk_size):
            chunk: List[Capitulo] = chapters[start : start + chunk_size]
            nums = [c.numero for c in chunk]
            chapter_range = f"{nums[0]}-{nums[-1]}"
            log.info(f"[Writer] Writing chapters {chapter_range}…")

            chapters_json = json.dumps(
                [c.model_dump(exclude={"prosa"}) for c in chunk],
                ensure_ascii=False,
                indent=2,
            )
            prompt = WRITER_USER.format(
                chapter_range=chapter_range,
                chapters_json=chapters_json,
                titulo=blueprint.titulo_obra,
                moraleja=strategy.moraleja,
                escenario=escenario_str,
            )

            prose = await self._generate(
                system=WRITER_SYSTEM,
                prompt=prompt,
                task_label=f"Escribiendo capítulos {chapter_range}",
                temperature=0.85,
                max_tokens=6144,
            )

            # Distribute prose among chunk chapters
            # Simple heuristic: split by chapter headings or distribute evenly
            chapter_sections = self._split_prose_by_chapters(prose, chunk)
            for cap, section in zip(chunk, chapter_sections):
                cap.prosa = section

        log.info(f"[Writer] All chapters written — {total} total")
        return blueprint

    @staticmethod
    def _split_prose_by_chapters(
        prose: str, chapters: List[Capitulo]
    ) -> List[str]:
        """Split the combined prose by chapter markers, or split evenly."""
        import re

        # Try splitting on "Capítulo N" / "CAPÍTULO N" headings
        pattern = re.compile(
            r"(?=cap[íi]tulo\s+\d+)", re.IGNORECASE
        )
        parts = pattern.split(prose)
        # Filter empty parts
        parts = [p.strip() for p in parts if p.strip()]

        if len(parts) == len(chapters):
            return parts

        # Fallback: split evenly
        if not parts:
            parts = [prose]

        chunk_size = max(1, len(prose) // len(chapters))
        result = []
        for i, cap in enumerate(chapters):
            start = i * chunk_size
            end = start + chunk_size if i < len(chapters) - 1 else len(prose)
            result.append(prose[start:end].strip())
        return result
