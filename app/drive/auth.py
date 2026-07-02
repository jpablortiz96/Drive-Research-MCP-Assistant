from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from app.config import Settings, get_settings

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


class DriveAuthError(RuntimeError):
    """Raised when local Google Drive OAuth cannot be completed."""


def get_drive_service(settings: Settings | None = None) -> Any:
    """Return an authenticated Google Drive API service.

    Uses installed-app OAuth for local MVP development. Secrets are loaded from
    `credentials.json`, user tokens are saved to `token.json`, and neither file is
    printed or committed.
    """
    active_settings = settings or get_settings()
    credentials = get_credentials(active_settings, run_local_flow=True)
    return build("drive", "v3", credentials=credentials)


def get_credentials(
    settings: Settings | None = None,
    *,
    run_local_flow: bool,
) -> Credentials:
    active_settings = settings or get_settings()
    credentials_path = Path(active_settings.google_credentials_path)
    token_path = Path(active_settings.google_token_path)
    scopes = active_settings.drive_scopes or SCOPES

    credentials: Credentials | None = None
    if token_path.exists():
        credentials = Credentials.from_authorized_user_file(str(token_path), scopes)

    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())

    if not credentials or not credentials.valid:
        if not run_local_flow:
            raise DriveAuthError("Google Drive token is missing or invalid. Run auth first.")
        if not credentials_path.exists():
            raise DriveAuthError(
                f"Google OAuth credentials file not found: {credentials_path}. "
                "Place credentials.json in the project root or set GOOGLE_CREDENTIALS_PATH."
            )

        flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), scopes)
        credentials = flow.run_local_server(port=0)

    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    return credentials


def get_auth_status(settings: Settings | None = None) -> dict[str, object]:
    active_settings = settings or get_settings()
    credentials_path = Path(active_settings.google_credentials_path)
    token_path = Path(active_settings.google_token_path)
    authenticated = False

    if token_path.exists():
        try:
            credentials = get_credentials(active_settings, run_local_flow=False)
            authenticated = credentials.valid
        except Exception:
            authenticated = False

    return {
        "credentials_file_found": credentials_path.exists(),
        "token_file_found": token_path.exists(),
        "authenticated": authenticated,
        "scopes": active_settings.drive_scopes or SCOPES,
    }


def get_authenticated_user_status(settings: Settings | None = None) -> dict[str, object]:
    service = get_drive_service(settings)
    try:
        about = service.about().get(fields="user(displayName,emailAddress)").execute()
    except Exception:
        return {"authenticated": True, "user": None}

    user = about.get("user") or {}
    return {
        "authenticated": True,
        "user": {
            "display_name": user.get("displayName"),
            "email": user.get("emailAddress"),
        },
    }

