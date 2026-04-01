"""Arquitecto — builds the 12-chapter blueprint from the strategy."""
from __future__ import annotations

import json

from app.agents.base import BaseAgent
from app.config.prompts import ARCHITECT_SYSTEM, ARCHITECT_USER
from app.config.settings import settings
from app.core.story import Blueprint, Capitulo, Escena, NarrativeStrategy
from app.integrations.ollama import OllamaPool
from app.utils.logger import get_logger

log = get_logger(__name__, settings.logs_dir)


class ArchitectAgent(BaseAgent):
    agent_id = "ollama-0"
    display_name = "Arquitecto"
    model = settings.model_architect
    sprite_id = "architect"
    color_hex = "#27ae60"

    def __init__(self, pool: OllamaPool) -> None:
        super().__init__(pool)

    async def build_blueprint(self, strategy: NarrativeStrategy) -> Blueprint:
        num_chapters = settings.max_chapters
        log.info(f"[Architect] Building {num_chapters}-chapter blueprint")

        strategy_json = strategy.model_dump_json(indent=2)
        prompt = ARCHITECT_USER.format(
            strategy_json=strategy_json,
            num_chapters=num_chapters,
        )
        system = ARCHITECT_SYSTEM.format(num_chapters=num_chapters)

        raw = await self._generate(
            system=system,
            prompt=prompt,
            task_label=f"Construyendo blueprint de {num_chapters} capítulos",
            temperature=0.7,
            max_tokens=8192,
        )

        data = self._extract_json(raw)
        if not data or "capitulos" not in data:
            raise ValueError("Architect returned no valid blueprint JSON")

        # Build typed model
        capitulos: list[Capitulo] = []
        for cap_data in data.get("capitulos", []):
            escenas: list[Escena] = []
            for esc_data in cap_data.get("escenas", []):
                escenas.append(
                    Escena(
                        numero_escena=esc_data.get("numero_escena", 1),
                        lugar=esc_data.get("lugar", ""),
                        personajes=esc_data.get("personajes", []),
                        accion=esc_data.get("accion", ""),
                        atmosfera=esc_data.get("atmosfera", ""),
                        prompt_imagen=esc_data.get("prompt_imagen", ""),
                    )
                )
            capitulos.append(
                Capitulo(
                    numero=cap_data.get("numero", len(capitulos) + 1),
                    titulo=cap_data.get("titulo", f"Capítulo {len(capitulos)+1}"),
                    sinopsis=cap_data.get("sinopsis", ""),
                    escenas=escenas,
                    notas_escritor=cap_data.get("notas_escritor"),
                )
            )

        blueprint = Blueprint(
            titulo_obra=data.get("titulo_obra", "Sin título"),
            subtitulo=data.get("subtitulo"),
            capitulos=capitulos,
            ficha_personajes=data.get("ficha_personajes", []),
            compatible_comic=data.get("compatible_comic", True),
            compatible_tts=data.get("compatible_tts", True),
            compatible_sd=data.get("compatible_sd", True),
        )

        log.info(
            f"[Architect] Blueprint ready — '{blueprint.titulo_obra}' "
            f"({len(blueprint.capitulos)} chapters)"
        )
        return blueprint
