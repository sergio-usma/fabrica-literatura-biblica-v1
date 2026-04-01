"""Google Drive integration — uploads story markdown files."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from app.config.settings import settings
from app.utils.logger import get_logger

log = get_logger(__name__, settings.logs_dir)

DRIVE_FOLDER_NAME = "INNOVALABS_Historias"


def _build_drive_service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    SCOPES = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    token_path = settings.google_token_path or str(settings.data_dir / "token.json")
    creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    return build("drive", "v3", credentials=creds)


class DriveClient:
    def __init__(self) -> None:
        self._service = None
        self._folder_id: Optional[str] = None

    def _svc(self):
        if self._service is None:
            self._service = _build_drive_service()
        return self._service

    def _get_or_create_folder(self) -> str:
        if self._folder_id:
            return self._folder_id

        svc = self._svc()
        query = (
            f"name='{DRIVE_FOLDER_NAME}' and "
            "mimeType='application/vnd.google-apps.folder' and trashed=false"
        )
        results = svc.files().list(q=query, fields="files(id,name)").execute()
        files = results.get("files", [])

        if files:
            self._folder_id = files[0]["id"]
        else:
            meta = {
                "name": DRIVE_FOLDER_NAME,
                "mimeType": "application/vnd.google-apps.folder",
            }
            folder = svc.files().create(body=meta, fields="id").execute()
            self._folder_id = folder["id"]
            log.info(f"Created Drive folder '{DRIVE_FOLDER_NAME}' id={self._folder_id}")

        return self._folder_id

    def upload_story(self, file_path: Path) -> Optional[str]:
        """Upload a markdown file to Drive. Returns the file URL or None on error."""
        try:
            from googleapiclient.http import MediaFileUpload

            folder_id = self._get_or_create_folder()
            svc = self._svc()

            media = MediaFileUpload(
                str(file_path),
                mimetype="text/markdown",
                resumable=True,
            )
            meta = {
                "name": file_path.name,
                "parents": [folder_id],
            }
            uploaded = (
                svc.files()
                .create(body=meta, media_body=media, fields="id,webViewLink")
                .execute()
            )
            url = uploaded.get("webViewLink", "")
            log.info(f"Uploaded '{file_path.name}' to Drive → {url}")
            return url
        except Exception as e:
            log.error(f"Drive upload failed for '{file_path}': {e}")
            return None
