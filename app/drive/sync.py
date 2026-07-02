from dataclasses import asdict

from app.drive.client import DriveFile, GoogleDriveClient


class DriveSyncService:
    """Manual Drive folder inspection for Step 1.

    No background jobs, deletes, or webhooks are implemented here. This service lists a
    folder, classifies files as supported/unsupported, and returns a preview summary.
    """

    def __init__(self, client: GoogleDriveClient | None = None) -> None:
        self.client = client or GoogleDriveClient()

    def preview_folder(self, *, folder_id: str, recursive: bool = True) -> dict[str, object]:
        files = self.client.list_files_in_folder(folder_id, recursive=recursive)
        supported = [file for file in files if file.is_supported]
        unsupported = [file for file in files if not file.is_supported and not file.is_folder]
        folders = [file for file in files if file.is_folder]

        return {
            "folder_id": folder_id,
            "recursive": recursive,
            "total_files_seen": len(files),
            "supported_files": len(supported),
            "unsupported_files": len(unsupported),
            "folders_seen": len(folders),
            "files": [_serialize_file(file) for file in files],
            "supported": [_serialize_file(file) for file in supported],
            "unsupported": [_serialize_file(file) for file in unsupported],
        }


def _serialize_file(drive_file: DriveFile) -> dict[str, object]:
    return asdict(drive_file)

