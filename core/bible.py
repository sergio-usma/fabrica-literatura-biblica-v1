"""GetBible API client + sequential bible state manager."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import httpx

from app.config.settings import settings
from app.core.story import BiblePassage, BibleState, BibleVerse
from app.utils.logger import get_logger
from app.utils.retry import async_retry

log = get_logger(__name__, settings.logs_dir)

# Canonical book order — mirrors CLAUDE.md pipeline order
BIBLE_BOOKS = [
    ("Proverbs", 31),
    ("Psalms", 150),
    ("Genesis", 50),
    ("Exodus", 40),
    ("Leviticus", 27),
    ("Numbers", 36),
    ("Deuteronomy", 34),
    ("Joshua", 24),
    ("Judges", 21),
    ("Ruth", 4),
    ("1Samuel", 31),
    ("2Samuel", 24),
    ("1Kings", 22),
    ("2Kings", 25),
    ("1Chronicles", 29),
    ("2Chronicles", 36),
    ("Ezra", 10),
    ("Nehemiah", 13),
    ("Esther", 10),
    ("Job", 42),
    ("Ecclesiastes", 12),
    ("SongofSolomon", 8),
    ("Isaiah", 66),
    ("Jeremiah", 52),
    ("Lamentations", 5),
    ("Ezekiel", 48),
    ("Daniel", 12),
    ("Hosea", 14),
    ("Joel", 3),
    ("Amos", 9),
    ("Obadiah", 1),
    ("Jonah", 4),
    ("Micah", 7),
    ("Nahum", 3),
    ("Habakkuk", 3),
    ("Zephaniah", 3),
    ("Haggai", 2),
    ("Zechariah", 14),
    ("Malachi", 4),
    ("Matthew", 28),
    ("Mark", 16),
    ("Luke", 24),
    ("John", 21),
    ("Acts", 28),
    ("Romans", 16),
    ("1Corinthians", 16),
    ("2Corinthians", 13),
    ("Galatians", 6),
    ("Ephesians", 6),
    ("Philippians", 4),
    ("Colossians", 4),
    ("1Thessalonians", 5),
    ("2Thessalonians", 3),
    ("1Timothy", 6),
    ("2Timothy", 4),
    ("Titus", 3),
    ("Philemon", 1),
    ("Hebrews", 13),
    ("James", 5),
    ("1Peter", 5),
    ("2Peter", 3),
    ("1John", 5),
    ("2John", 1),
    ("3John", 1),
    ("Jude", 1),
    ("Revelation", 22),
]

# Approximate verse counts per chapter (simplified — use 30 as safe default)
DEFAULT_VERSES_PER_CHAPTER = 30


class BibleStateManager:
    """Reads/writes bible_state.json, advances position sequentially."""

    def __init__(self, state_path: Optional[Path] = None) -> None:
        self._path = state_path or (settings.data_dir / "bible_state.json")
        self._state: BibleState = self._load()

    def _load(self) -> BibleState:
        if self._path.exists():
            try:
                return BibleState(**json.loads(self._path.read_text()))
            except Exception as e:
                log.warning(f"bible_state.json corrupt, resetting: {e}")
        return BibleState()

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(self._state.model_dump_json(indent=2), encoding="utf-8")

    @property
    def current(self) -> BibleState:
        return self._state

    def advance(self) -> None:
        """Move verse pointer forward by `bible_verses_count` verses."""
        s = self._state
        n = settings.bible_verses_count
        _, total_chapters = BIBLE_BOOKS[s.book_index]

        # Move verse window
        s.verse_start += n
        if s.verse_start > DEFAULT_VERSES_PER_CHAPTER:
            s.verse_start = 1
            s.chapter += 1
            if s.chapter > total_chapters:
                s.chapter = 1
                s.book_index = (s.book_index + 1) % len(BIBLE_BOOKS)

        s.total_generated += 1
        self._save()
        log.info(
            f"Bible position → {BIBLE_BOOKS[s.book_index][0]} "
            f"{s.chapter}:{s.verse_start}"
        )

    def current_reference(self) -> str:
        s = self._state
        book = BIBLE_BOOKS[s.book_index][0]
        end = s.verse_start + settings.bible_verses_count - 1
        return f"{book} {s.chapter}:{s.verse_start}-{end}"


class BibleClient:
    """Async GetBible API v2 client."""

    def __init__(self) -> None:
        self._base = settings.bible_api_base
        self._translation = settings.bible_translation
        self._state = BibleStateManager()

    @property
    def state_manager(self) -> BibleStateManager:
        return self._state

    @async_retry(attempts=3, wait_min=2, wait_max=15)
    async def fetch_passage(self) -> BiblePassage:
        s = self._state.current
        book, _ = BIBLE_BOOKS[s.book_index]
        end_verse = s.verse_start + settings.bible_verses_count - 1
        ref = f"{book}+{s.chapter}:{s.verse_start}-{end_verse}"
        url = f"{self._base}/{self._translation}/{ref}"

        log.info(f"Fetching {url}")
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()

        verses: list[BibleVerse] = []
        # GetBible v2 response: { "sse": { "book_name": {...}, "chapter": { "1": {...} } } }
        translation_data = data.get(self._translation, data)
        for _book_key, book_data in translation_data.items():
            if not isinstance(book_data, dict):
                continue
            chapter_data = book_data.get("chapter", {})
            book_name = book_data.get("book_name", book)
            for verse_num, verse_data in chapter_data.items():
                if isinstance(verse_data, dict):
                    verses.append(
                        BibleVerse(
                            book=book_name,
                            chapter=s.chapter,
                            verse=int(verse_num),
                            text=verse_data.get("text", "").strip(),
                        )
                    )

        verses.sort(key=lambda v: v.verse)

        referencia = (
            f"{book} {s.chapter}:{s.verse_start}-{end_verse}"
        )
        log.info(f"Fetched {len(verses)} verses for {referencia}")
        return BiblePassage(referencia=referencia, translation=self._translation, verses=verses)
