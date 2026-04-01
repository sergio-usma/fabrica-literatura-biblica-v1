"""Ollama agent pool — manages multiple Ollama endpoints as live agents."""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

from app.config.settings import settings
from app.utils.logger import get_logger
from app.utils.retry import async_retry

log = get_logger(__name__, settings.logs_dir)


class AgentState(str, Enum):
    IDLE = "IDLE"
    LOADING = "LOADING"       # Model loading
    THINKING = "THINKING"     # LLM generating
    DONE = "DONE"
    ERROR = "ERROR"


@dataclass
class OllamaAgent:
    """Represents one Ollama endpoint with its current status."""

    url: str
    agent_id: str
    model: str = ""
    state: AgentState = AgentState.IDLE
    current_task: str = ""
    tokens_generated: int = 0
    tokens_per_second: float = 0.0
    last_response_ms: float = 0.0
    error_message: str = ""
    vram_used_gb: float = 0.0
    _client: Optional[httpx.AsyncClient] = field(default=None, repr=False)

    def get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.url,
                timeout=settings.ollama_timeout,
            )
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "agent_id": self.agent_id,
            "model": self.model,
            "state": self.state.value,
            "current_task": self.current_task,
            "tokens_generated": self.tokens_generated,
            "tokens_per_second": round(self.tokens_per_second, 1),
            "last_response_ms": round(self.last_response_ms),
            "error_message": self.error_message,
            "vram_used_gb": round(self.vram_used_gb, 2),
        }


class OllamaPool:
    """
    Pool of Ollama agents. On Jetson (single GPU) there is typically one URL,
    but the architecture supports multiple endpoints for future multi-node setups.
    """

    def __init__(self) -> None:
        self._agents: List[OllamaAgent] = []
        for i, url in enumerate(settings.ollama_url_list):
            self._agents.append(
                OllamaAgent(url=url, agent_id=f"ollama-{i}")
            )
        log.info(f"OllamaPool initialized with {len(self._agents)} endpoint(s)")

    @property
    def agents(self) -> List[OllamaAgent]:
        return self._agents

    def get_agent(self, agent_id: str) -> Optional[OllamaAgent]:
        for a in self._agents:
            if a.agent_id == agent_id:
                return a
        return None

    def primary(self) -> OllamaAgent:
        return self._agents[0]

    async def check_health(self) -> None:
        for agent in self._agents:
            try:
                async with httpx.AsyncClient(timeout=5) as c:
                    r = await c.get(f"{agent.url}/api/tags")
                    if r.status_code == 200:
                        tags = r.json().get("models", [])
                        loaded = [m.get("name", "") for m in tags if m.get("size")]
                        agent.model = loaded[0] if loaded else ""
                        agent.state = AgentState.IDLE
            except Exception as e:
                agent.state = AgentState.ERROR
                agent.error_message = str(e)

    async def generate(
        self,
        agent_id: str,
        model: str,
        system: str,
        prompt: str,
        task_label: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        agent = self.get_agent(agent_id) or self.primary()
        agent.model = model
        agent.state = AgentState.LOADING
        agent.current_task = task_label
        agent.tokens_generated = 0
        agent.error_message = ""

        t0 = time.perf_counter()
        full_text = ""

        try:
            payload = {
                "model": model,
                "system": system,
                "prompt": prompt,
                "stream": True,
                "options": {
                    "temperature": temperature,
                    "num_predict": max_tokens,
                    "keep_alive": settings.ollama_keep_alive,
                },
            }

            client = agent.get_client()
            agent.state = AgentState.THINKING

            async with client.stream(
                "POST", "/api/generate", json=payload
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    token = chunk.get("response", "")
                    full_text += token
                    agent.tokens_generated += 1

                    if chunk.get("done"):
                        stats = chunk
                        elapsed_ns = stats.get("total_duration", 0)
                        tok_count = stats.get("eval_count", agent.tokens_generated)
                        eval_ns = stats.get("eval_duration", elapsed_ns)
                        agent.tokens_per_second = (
                            tok_count / (eval_ns / 1e9) if eval_ns > 0 else 0
                        )
                        break

            elapsed_ms = (time.perf_counter() - t0) * 1000
            agent.last_response_ms = elapsed_ms
            agent.state = AgentState.DONE
            log.info(
                f"[{agent.agent_id}] {model} — {agent.tokens_generated} tokens "
                f"@ {agent.tokens_per_second:.1f} t/s ({elapsed_ms:.0f}ms)"
            )
            return full_text.strip()

        except Exception as e:
            agent.state = AgentState.ERROR
            agent.error_message = str(e)
            log.error(f"[{agent.agent_id}] generate failed: {e}")
            raise

        finally:
            # Reset to IDLE after a short delay so dashboard shows completion
            await asyncio.sleep(2)
            if agent.state != AgentState.ERROR:
                agent.state = AgentState.IDLE
                agent.current_task = ""

    async def restart_ollama(self, agent_id: str) -> bool:
        """Best-effort: tries the Ollama /api/ps endpoint (no official restart API)."""
        agent = self.get_agent(agent_id) or self.primary()
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                await c.delete(f"{agent.url}/api/generate")
            agent.state = AgentState.IDLE
            return True
        except Exception:
            return False

    async def close(self) -> None:
        for a in self._agents:
            await a.close()
