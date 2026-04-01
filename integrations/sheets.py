"""Google Sheets integration — queue management for story pipeline."""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

from app.config.settings import settings
from app.core.story import QueueRow, QueueStatus
from app.utils.logger import get_logger
from app.utils.retry import async_retry

log = get_logger(__name__, settings.logs_dir)

# Column order as defined in CLAUDE.md
COLUMNS = ["ID", "Fecha", "Tema", "Contexto", "Estado", "Path_Archivo", "Moraleja", "Blueprint_JSON", "Error_Log"]


def _build_service():
    """Lazy-build the Google Sheets service — avoids import errors when creds absent."""
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build

        SCOPES = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ]

        creds = None
        token_path = settings.google_token_path or str(settings.data_dir / "token.json")
        creds_path = settings.google_credentials_path

        if Path(token_path).exists():
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not creds_path or not Path(creds_path).exists():
                    raise FileNotFoundError(
                        f"Google credentials not found at '{creds_path}'. "
                        "Set GOOGLE_CREDENTIALS_PATH in .env"
                    )
                flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
                creds = flow.run_local_server(port=0)
            Path(token_path).write_text(creds.to_json())

        return build("sheets", "v4", credentials=creds)
    except ImportError as e:
        raise ImportError(f"Google API client not installed: {e}")


class SheetsClient:
    def __init__(self) -> None:
        self._spreadsheet_id = settings.gsheets_spreadsheet_id
        self._tab = settings.gsheets_queue_tab
        self._service = None

    def _svc(self):
        if self._service is None:
            self._service = _build_service()
        return self._service

    def _range(self, r: str = "") -> str:
        if r:
            return f"'{self._tab}'!{r}"
        return f"'{self._tab}'"

    def is_configured(self) -> bool:
        return bool(self._spreadsheet_id)

    def get_all_rows(self) -> List[QueueRow]:
        if not self.is_configured():
            return []
        result = (
            self._svc()
            .spreadsheets()
            .values()
            .get(spreadsheetId=self._spreadsheet_id, range=self._range("A2:I"))
            .execute()
        )
        rows = result.get("values", [])
        out: List[QueueRow] = []
        for row in rows:
            while len(row) < len(COLUMNS):
                row.append("")
            try:
                out.append(
                    QueueRow(
                        id=row[0],
                        fecha=row[1],
                        tema=row[2],
                        contexto=row[3],
                        estado=QueueStatus(row[4]) if row[4] in QueueStatus._value2member_map_ else QueueStatus.PENDING,
                        path_archivo=row[5],
                        moraleja=row[6],
                        blueprint_json=row[7],
                        error_log=row[8],
                    )
                )
            except Exception as e:
                log.warning(f"Skipping malformed row: {e}")
        return out

    def append_row(self, row: QueueRow) -> None:
        if not self.is_configured():
            return
        values = [
            [
                row.id, row.fecha, row.tema, row.contexto,
                row.estado.value, row.path_archivo, row.moraleja,
                row.blueprint_json, row.error_log,
            ]
        ]
        self._svc().spreadsheets().values().append(
            spreadsheetId=self._spreadsheet_id,
            range=self._range("A:I"),
            valueInputOption="RAW",
            body={"values": values},
        ).execute()

    def update_row_status(
        self,
        row_id: str,
        status: QueueStatus,
        path_archivo: str = "",
        moraleja: str = "",
        error_log: str = "",
    ) -> None:
        """Find row by ID and update Estado + metadata columns."""
        if not self.is_configured():
            return
        all_rows = self.get_all_rows()
        for idx, row in enumerate(all_rows):
            if row.id == row_id:
                sheet_row = idx + 2  # +1 for header, +1 for 1-indexed
                values = [[
                    row.id, row.fecha, row.tema, row.contexto,
                    status.value,
                    path_archivo or row.path_archivo,
                    moraleja or row.moraleja,
                    row.blueprint_json,
                    error_log or row.error_log,
                ]]
                self._svc().spreadsheets().values().update(
                    spreadsheetId=self._spreadsheet_id,
                    range=self._range(f"A{sheet_row}:I{sheet_row}"),
                    valueInputOption="RAW",
                    body={"values": values},
                ).execute()
                log.info(f"Sheet row {sheet_row} updated → {status.value}")
                return
        log.warning(f"Row ID {row_id} not found in sheet")
