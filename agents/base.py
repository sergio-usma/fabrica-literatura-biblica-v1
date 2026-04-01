"""Abstract base agent — all pipeline agents extend this."""
from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from app.integrations.ollama import AgentState, OllamaPool
from app.utils.logger import get_logger
from app.config.settings import settings

log = get_logger(__name__, settings.logs_dir)


class BaseAgent(ABC):
    """Base class for all INNOVALABS narrative agents."""

    #: Override in subclass
    agent_id: str = "base"
    display_name: str = "Agent"
    model: str = ""
    sprite_id: str = "villager"
    color_hex: str = "#888888"

    def __init__(self, pool: OllamaPool) -> None:
        self._pool = pool

    @property
    def ollama_agent(self):
        return self._pool.get_agent(self.agent_id) or self._pool.primary()

    @property
    def state(self) -> AgentState:
        return self.ollama_agent.state

    def to_dict(self) -> Dict[str, Any]:
        a = self.ollama_agent
        return {
            "agent_id": self.agent_id,
            "display_name": self.display_name,
            "model": self.model,
            "sprite_id": self.sprite_id,
            "color_hex": self.color_hex,
            **a.to_dict(),
        }

    async def _generate(
        self,
        system: str,
        prompt: str,
        task_label: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        return await self._pool.generate(
            agent_id=self.agent_id,
            model=self.model,
            system=system,
            prompt=prompt,
            task_label=task_label,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def _extract_json(self, text: str) -> Dict[str, Any]:
        """Extract first valid JSON object from LLM output."""
        # Strip markdown fences
        text = re.sub(r"```(?:json)?\s*", "", text)
        text = re.sub(r"```\s*", "", text)

        # Try full text first
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            pass

        # Find first { ... } block
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        log.warning(f"[{self.agent_id}] Could not extract JSON from response")
        return {}
