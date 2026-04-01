"""Pydantic data models for stories, blueprints and pipeline state."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────────────────────

class QueueStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    FAILED_OOM = "FAILED_OOM"


# ── Bible ────────────────────────────────────────────────────────────────────

class BibleState(BaseModel):
    book_index: int = 0
    chapter: int = 1
    verse_start: int = 1
    total_generated: int = 0


class BibleVerse(BaseModel):
    book: str
    chapter: int
    verse: int
    text: str


class BiblePassage(BaseModel):
    referencia: str
    translation: str = "sse"
    verses: List[BibleVerse]

    @property
    def full_text(self) -> str:
        lines = []
        for v in self.verses:
            lines.append(f"{v.chapter}:{v.verse} — {v.text}")
        return "\n".join(lines)


# ── Strategy (Strategist output) ─────────────────────────────────────────────

class Escenario(BaseModel):
    lugar: str
    epoca: str
    atmosfera: str


class Personaje(BaseModel):
    nombre: str
    arquetipo: str
    descripcion: str
    prompt_sd: Optional[str] = None


class NarrativeStrategy(BaseModel):
    moraleja: str
    escenario: Escenario
    personajes: List[Personaje]
    elementos_magicos: List[str]
    tema_central: str
    tono: str
    premisa_ggm: str


# ── Blueprint (Architect output) ─────────────────────────────────────────────

class DialogoTTS(BaseModel):
    id: int
    texto: str


class Escena(BaseModel):
    numero_escena: int
    lugar: str
    personajes: List[str]
    accion: str
    atmosfera: str
    prompt_imagen: str
    dialogo_tts: Optional[DialogoTTS] = None


class Capitulo(BaseModel):
    numero: int
    titulo: str
    sinopsis: str
    escenas: List[Escena] = []
    notas_escritor: Optional[str] = None
    prosa: Optional[str] = None     # filled by Writer


class Blueprint(BaseModel):
    titulo_obra: str
    subtitulo: Optional[str] = None
    capitulos: List[Capitulo]
    ficha_personajes: List[Dict[str, Any]] = []
    compatible_comic: bool = True
    compatible_tts: bool = True
    compatible_sd: bool = True


# ── Story (final assembled output) ───────────────────────────────────────────

class Story(BaseModel):
    id: str
    referencia: str
    fecha: str = Field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    moraleja: str
    escenario: str
    personajes: List[str] = []
    temas: List[str] = []
    titulo: str = ""
    prosa_completa: str = ""
    blueprint: Optional[Blueprint] = None
    strategy: Optional[NarrativeStrategy] = None
    path_archivo: Optional[str] = None
    status: QueueStatus = QueueStatus.PENDING


# ── Queue row ────────────────────────────────────────────────────────────────

class QueueRow(BaseModel):
    id: str
    fecha: str
    tema: str
    contexto: str
    estado: QueueStatus
    path_archivo: str = ""
    moraleja: str = ""
    blueprint_json: str = ""
    error_log: str = ""


# ── Story memory snapshot ────────────────────────────────────────────────────

class StoryMemoryEntry(BaseModel):
    id: str
    referencia: str
    moraleja: str
    escenario: str
    personajes: List[str] = []
    temas: List[str] = []
    fecha: str


class StoryMemory(BaseModel):
    recent_stories: List[StoryMemoryEntry] = []
    max_entries: int = 10
