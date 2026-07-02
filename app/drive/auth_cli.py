from app.config import get_settings
from app.drive.auth import DriveAuthError, get_auth_status, get_authenticated_user_status


def main() -> None:
    settings = get_settings()
    status = get_auth_status(settings)
    if not status["credentials_file_found"]:
        print(
            "Google OAuth credentials file not found. "
            f"Expected: {settings.google_credentials_path}"
        )
        print("Download an OAuth Desktop client credentials.json from Google Cloud first.")
        return

    try:
        user_status = get_authenticated_user_status(settings)
    except DriveAuthError as exc:
        print(str(exc))
        return

    print(f"Google Drive auth complete. Token saved to: {settings.google_token_path}")
    user = user_status.get("user")
    if isinstance(user, dict) and user.get("email"):
        print(f"Authenticated user: {user.get('email')}")
    else:
        print("Authenticated user status: ok")


if __name__ == "__main__":
    main()

