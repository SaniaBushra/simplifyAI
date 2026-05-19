from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

from googleapiclient.discovery import build
from google.oauth2 import service_account
from googleapiclient.errors import HttpError


def _load_service_account_credentials() -> Optional[service_account.Credentials]:
    """
    Load service account credentials from env.

    Supports:
      - GOOGLE_APPLICATION_CREDENTIALS_PATH (file path)
      - GOOGLE_SERVICE_ACCOUNT_JSON (raw JSON)

    Returns None if credentials are missing/invalid.
    """
    json_raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON")
    path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS_PATH")

    try:
        if json_raw and json_raw.strip():
            info = json.loads(json_raw)
            scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
            return service_account.Credentials.from_service_account_info(info, scopes=scopes)

        if path and path.strip():
            scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
            return service_account.Credentials.from_service_account_file(path, scopes=scopes)
    except Exception:
        return None

    return None


def log_to_google_sheets(
    *,
    name: str,
    email: str,
    company: str,
    timestamp_iso: str,
    status: str,
    drive_link: str,
) -> None:
    """
    Append a row to Google Sheets (bonus feature).

    Env vars required for this feature:
      - GOOGLE_SHEETS_SPREADSHEET_ID
      - GOOGLE_SHEETS_TAB_NAME
      - Service account creds via GOOGLE_APPLICATION_CREDENTIALS_PATH or GOOGLE_SERVICE_ACCOUNT_JSON

    Gracefully no-ops if credentials/ids missing.
    """
    creds = _load_service_account_credentials()
    spreadsheet_id = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", "").strip()
    tab_name = os.getenv("GOOGLE_SHEETS_TAB_NAME", "Leads").strip()

    if not creds or not spreadsheet_id:
        return

    try:
        service = build("sheets", "v4", credentials=creds)
        values = [[name, email, company, timestamp_iso, status, drive_link]]
        body = {"values": values}
        service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range=f"{tab_name}!A:F",
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body=body,
        ).execute()
    except HttpError:
        return
    except Exception:
        return


def archive_pdf_to_drive(
    *,
    pdf_bytes: bytes,
    filename: str,
) -> str:
    """
    Upload PDF to Google Drive and return a shareable-ish link.

    Env vars required for this feature:
      - GOOGLE_DRIVE_FOLDER_ID
      - Service account creds via GOOGLE_APPLICATION_CREDENTIALS_PATH or GOOGLE_SERVICE_ACCOUNT_JSON

    Gracefully no-ops if credentials/folder missing and returns empty string.
    """
    creds = _load_service_account_credentials()
    folder_id = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "").strip()
    if not creds or not folder_id:
        return ""

    try:
        drive = build("drive", "v3", credentials=creds)

        media_body = pdf_bytes  # used with simple upload below

        file_metadata = {
            "name": filename,
            "parents": [folder_id],
        }

        # For googleapiclient, need MediaIoBaseUpload, but to keep dependencies minimal and robust,
        # we do an in-memory upload via byte string using a BytesIO.
        from io import BytesIO
        from googleapiclient.http import MediaIoBaseUpload

        file_stream = BytesIO(media_body)
        media = MediaIoBaseUpload(file_stream, mimetype="application/pdf", resumable=False)

        created = drive.files().create(body=file_metadata, media_body=media, fields="id,webViewLink").execute()
        file_id = created.get("id", "")
        web_view_link = created.get("webViewLink", "")

        # If webViewLink not present, provide a fallback link.
        if web_view_link:
            return web_view_link
        if file_id:
            return f"https://drive.google.com/file/d/{file_id}/view"
        return ""
    except HttpError:
        return ""
    except Exception:
        return ""
