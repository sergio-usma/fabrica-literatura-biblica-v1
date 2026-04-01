"""Narrative story memory — keeps last N stories for universe continuity."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from app.config.settings import settings
from app.core.story import Story, StoryMemory, StoryMemoryEntry
from app.utils.logger import get_logger

log = get_logger(__name__, settings.logs_dir)


class StoryMemoryManager:
    def __init__(self, path: Optional[Path] = None) -> None:
        self._path = path or (settings.data_dir / "story_memory.json")
        self._memory: StoryMemory = self._load()

    def _load(self) -> StoryMemory:
        if self._path.exists():
            try:
                return StoryMemory(**json.loads(self._path.read_text()))
            except Exception as e:
                log.warning(f"story_memory.json corrupt, resetting: {e}")
        return StoryMemory()

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(self._memory.model_dump_json(indent=2), encoding="utf-8")

    @property
    def recent(self) -> list[StoryMemoryEntry]:
        return self._memory.recent_stories

    def add(self, story: Story) -> None:
        entry = StoryMemoryEntry(
            id=story.id,
            referencia=story.referencia,
            moraleja=story.moraleja,
            escenario=story.escenario,
            personajes=story.personajes,
            temas=story.temas,
            fecha=story.fecha,
        )
        self._memory.recent_stories.insert(0, entry)
        # Trim to max
        self._memory.recent_stories = self._memory.recent_stories[
            : self._memory.max_entries
        ]
        self._save()
        log.info(f"Story memory updated — {len(self._memory.recent_stories)} entries")

    def context_summary(self) -> str:
        """Returns a short paragraph for the LLM to build on previous stories."""
        if not self._memory.recent_stories:
            return "No hay historias previas en la memoria del universo narrativo."
        lines = ["Historias previas en el universo INNOVALABS:"]
        for e in self._memory.recent_stories[:5]:
            lines.append(
                f"• [{e.referencia}] {e.moraleja} — Escenario: {e.escenario}"
            )
        return "\n".join(lines)
