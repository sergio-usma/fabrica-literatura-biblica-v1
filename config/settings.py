"""Central configuration — loaded once at startup from .env / environment."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ── Ollama ──────────────────────────────────────────────────────────────
    # Comma-separated list allows multiple Ollama endpoints (agent pool)
    ollama_urls: str = "http://localhost:11434"
    ollama_timeout: int = 600          # seconds; writer chunks are slow
    ollama_keep_alive: int = 120       # seconds model stays loaded after use
    ollama_max_loaded_models: int = 1  # Jetson constraint

    # ── Models ──────────────────────────────────────────────────────────────
    model_strategist: str = "mistral-nemo:latest"
    model_architect: str = "deepseek-r1:8b"
    model_writer: str = "gpt-oss:20b"
    model_editor: str = "nemotron-3-nano:latest"

    # ── Bible ───────────────────────────────────────────────────────────────
    bible_api_base: str = "https://query.getbible.net/v2"
    bible_translation: str = "sse"
    bible_verses_count: int = 10

    # ── Google ──────────────────────────────────────────────────────────────
    gsheets_spreadsheet_id: str = ""
    google_credentials_path: str = ""  # path to client_secret_*.json
    google_token_path: str = ""        # path to token.json (auto-generated)
    gsheets_queue_tab: str = "Queue_Historias"

    # ── Paths ───────────────────────────────────────────────────────────────
    base_dir: Path = Path(__file__).parents[2]

    @property
    def data_dir(self) -> Path:
        return self.base_dir / "data"

    @property
    def logs_dir(self) -> Path:
        return self.base_dir / "logs"

    @property
    def historias_dir(self) -> Path:
        return self.base_dir / "data"

    # ── Pipeline ────────────────────────────────────────────────────────────
    max_chapters: int = 12
    writer_chunk_size: int = 3   # chapters per writer LLM call
    pipeline_interval_hours: int = 6

    # ── Dashboard ───────────────────────────────────────────────────────────
    dashboard_host: str = "0.0.0.0"
    dashboard_port: int = 9999

    # ── Derived helpers ─────────────────────────────────────────────────────
    @property
    def ollama_url_list(self) -> List[str]:
        return [u.strip() for u in self.ollama_urls.split(",") if u.strip()]


# Singleton
settings = Settings()
