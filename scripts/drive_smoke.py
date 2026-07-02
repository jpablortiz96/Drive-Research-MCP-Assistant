import argparse

from app.config import get_settings
from app.drive.auth import get_auth_status
from app.drive.client import GoogleDriveClient
from app.drive.sync import DriveSyncService


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke test Google Drive auth and folder listing.")
    parser.add_argument("--folder-id", required=True, help="Google Drive folder id to inspect.")
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="Only list direct children of the folder.",
    )
    args = parser.parse_args()

    settings = get_settings()
    status = get_auth_status(settings)
    print("Drive auth status:")
    print(f"  credentials_file_found: {status['credentials_file_found']}")
    print(f"  token_file_found: {status['token_file_found']}")
    print(f"  authenticated: {status['authenticated']}")
    print(f"  scopes: {', '.join(status['scopes'])}")

    service = DriveSyncService(GoogleDriveClient(settings=settings))
    preview = service.preview_folder(folder_id=args.folder_id, recursive=not args.no_recursive)

    print("\nFolder preview:")
    print(f"  folder_id: {preview['folder_id']}")
    print(f"  total_files_seen: {preview['total_files_seen']}")
    print(f"  supported_files: {preview['supported_files']}")
    print(f"  unsupported_files: {preview['unsupported_files']}")
    print(f"  folders_seen: {preview['folders_seen']}")

    print("\nFiles:")
    for file in preview["files"]:
        supported = "supported" if file["is_supported"] else "unsupported"
        if file["is_folder"]:
            supported = "folder"
        print(f"  - {file['name']} [{supported}]")
        print(f"    id: {file['id']}")
        print(f"    mime_type: {file['mime_type']}")
        print(f"    web_link: {file['web_view_link']}")


if __name__ == "__main__":
    main()
