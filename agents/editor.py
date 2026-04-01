"""Editor — proofreads and polishes the full story in Spanish."""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.config.prompts import EDITOR_SYSTEM, EDITOR_USER
from app.config.settings import settings
from app.core.story import Blueprint, NarrativeStrategy
from app.integrations.ollama import OllamaPool
from app.utils.logger import get_logger

log = get_logger(__name__, settings.logs_dir)


class EditorAgent(BaseAgent):
    agent_id = "ollama-0"
    display_name = "Editor"
    model = settings.model_editor
    sprite_id = "editor"
    color_hex = "#e67e22"

    def __init__(self, pool: OllamaPool) -> None:
        super().__init__(pool)

    async def edit(self, raw_story: str) -> str:
        log.info(
            f"[Editor] Editing story — {len(raw_story):,} chars using {self.model}"
        )

        # For very long stories, edit chapter by chapter
        if len(raw_story) > 12_000:
            return await self._edit_in_parts(raw_story)

        prompt = EDITOR_USER.format(raw_story=raw_story)
        edited = await self._generate(
            system=EDITOR_SYSTEM,
            prompt=prompt,
            task_label="Editando y puliendo historia",
            temperature=0.3,
            max_tokens=8192,
        )
        log.info(f"[Editor] Done — {len(edited):,} chars")
        return edited

    async def _edit_in_parts(self, story: str) -> str:
        """Edit long stories in 6000-char windows."""
        import re

        chunk_size = 6000
        parts = []
        for i in range(0, len(story), chunk_size):
            chunk = story[i : i + chunk_size]
            prompt = EDITOR_USER.format(raw_story=chunk)
            edited_chunk = await self._generate(
                system=EDITOR_SYSTEM,
                prompt=prompt,
                task_label=f"Editando parte {i // chunk_size + 1}",
                temperature=0.3,
                max_tokens=8192,
            )
            parts.append(edited_chunk)
            log.info(f"[Editor] Part {i // chunk_size + 1} done")
        return "\n\n".join(parts)
