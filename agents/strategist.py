"""Teólogo Narrativo — extracts GGM premise from Bible verses."""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.config.prompts import STRATEGIST_SYSTEM, STRATEGIST_USER
from app.config.settings import settings
from app.core.story import BiblePassage, Escenario, NarrativeStrategy, Personaje
from app.integrations.ollama import OllamaPool
from app.utils.logger import get_logger

log = get_logger(__name__, settings.logs_dir)


class StrategistAgent(BaseAgent):
    agent_id = "ollama-0"
    display_name = "Teólogo Narrativo"
    model = settings.model_strategist
    sprite_id = "theologian"
    color_hex = "#4a90d9"

    def __init__(self, pool: OllamaPool) -> None:
        super().__init__(pool)

    async def analyze(
        self, passage: BiblePassage, memory_context: str = ""
    ) -> NarrativeStrategy:
        log.info(f"[Strategist] Analyzing {passage.referencia}")

        context_block = ""
        if memory_context:
            context_block = f"\n\nContexto del universo narrativo previo:\n{memory_context}"

        prompt = STRATEGIST_USER.format(
            verses_text=passage.full_text,
            referencia=passage.referencia,
        ) + context_block

        raw = await self._generate(
            system=STRATEGIST_SYSTEM,
            prompt=prompt,
            task_label=f"Analizando {passage.referencia}",
            temperature=0.8,
            max_tokens=2048,
        )

        data = self._extract_json(raw)
        if not data:
            raise ValueError(f"Strategist returned no valid JSON for {passage.referencia}")

        # Map to typed model
        escenario_raw = data.get("escenario", {})
        personajes_raw = data.get("personajes", [])

        strategy = NarrativeStrategy(
            moraleja=data.get("moraleja", "La fe mueve montañas."),
            escenario=Escenario(
                lugar=escenario_raw.get("lugar", ""),
                epoca=escenario_raw.get("epoca", ""),
                atmosfera=escenario_raw.get("atmosfera", ""),
            ),
            personajes=[
                Personaje(
                    nombre=p.get("nombre", ""),
                    arquetipo=p.get("arquetipo", ""),
                    descripcion=p.get("descripcion", ""),
                )
                for p in personajes_raw
                if isinstance(p, dict)
            ],
            elementos_magicos=data.get("elementos_magicos", []),
            tema_central=data.get("tema_central", ""),
            tono=data.get("tono", "épico"),
            premisa_ggm=data.get("premisa_ggm", ""),
        )

        log.info(f"[Strategist] Strategy ready — moraleja: {strategy.moraleja[:60]}…")
        return strategy
