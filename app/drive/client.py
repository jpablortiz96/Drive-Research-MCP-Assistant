import re
from dataclasses import dataclass
from io import FileIO
from pathlib import Path
from typing import Any

from googleapiclient.http import MediaIoBaseDownload

from app.config import Settings, get_settings
from app.drive.auth import get_drive_service

FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
GOOGLE_DOC_MIME_TYPE = "application/vnd.google-apps.document"
GOOGLE_DOC_EXPORT_MIME_TYPE = "text/plain"

SUPPORTED_MIME_TYPES = {
    "text/plain",
    "application/pdf",
    GOOGLE_DOC_MIME_TYPE,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "image/png",
    "image/jpeg",
    "image/webp",
}

SOURCE_TYPE_BY_MIME_TYPE = {
    "text/plain": "text_file",
    "application/pdf": "pdf",
    GOOGLE_DOC_MIME_TYPE: "google_doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "image/png": "image_ocr",
    "image/jpeg": "image_ocr",
    "image/webp": "image_ocr",
}


@dataclass(frozen=True)
class DriveFile:
    id: str
    name: str
    mime_type: str
    size: int | None = None
    modified_time: str | None = None
    web_view_link: str | None = None
    parents: list[str] | None = None
    source_type: str = "unsupported"
    is_folder: bool = False
    is_supported: bool = False
    export_mime_type: str | None = None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "DriveFile":
        mime_type = data.get("mimeType", "")
        is_folder = mime_type == FOLDER_MIME_TYPE
        is_supported = mime_type in SUPPORTED_MIME_TYPES
        export_mime_type = (
            GOOGLE_DOC_EXPORT_MIME_TYPE if mime_type == GOOGLE_DOC_MIME_TYPE else None
        )
        size = data.get("size")
        return cls(
            id=data["id"],
            name=data.get("name", data["id"]),
            mime_type=mime_type,
            size=int(size) if size is not None else None,
            modified_time=data.get("modifiedTime"),
            web_view_link=data.get("webViewLink"),
            parents=data.get("parents", []),
            source_type=SOURCE_TYPE_BY_MIME_TYPE.get(
                mime_type,
                "folder" if is_folder else "unsupported",
            ),
            is_folder=is_folder,
            is_supported=is_supported,
            export_mime_type=export_mime_type,
        )


class GoogleDriveClient:
    """Small Google Drive API wrapper for local MVP indexing."""

    def __init__(self, service: Any | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.service = service or get_drive_service(self.settings)

    def list_files_in_folder(self, folder_id: str, recursive: bool = True) -> list[DriveFile]:
        files = self._list_direct_children(folder_id)
        if not recursive:
            return files

        all_files: list[DriveFile] = []
        pending = list(files)
        while pending:
            drive_file = pending.pop(0)
            all_files.append(drive_file)
            if drive_file.is_folder:
                children = self._list_direct_children(drive_file.id)
                pending.extend(children)
        return all_files

    def get_file_metadata(self, file_id: str) -> DriveFile:
        data = (
            self.service.files()
            .get(
                fileId=file_id,
                fields=_file_fields(),
                supportsAllDrives=True,
            )
            .execute()
        )
        return DriveFile.from_api(data)

    def download_file(self, file_id: str, destination_dir: str | Path) -> Path:
        drive_file = self.get_file_metadata(file_id)
        destination = Path(destination_dir)
        destination.mkdir(parents=True, exist_ok=True)
        output_path = _unique_path(destination / _safe_filename(drive_file.name))

        request = self.service.files().get_media(fileId=file_id, supportsAllDrives=True)
        with FileIO(output_path, "wb") as handle:
            downloader = MediaIoBaseDownload(handle, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        return output_path

    def export_google_workspace_file(
        self,
        file_id: str,
        mime_type: str,
        destination_dir: str | Path,
    ) -> Path:
        drive_file = self.get_file_metadata(file_id)
        destination = Path(destination_dir)
        destination.mkdir(parents=True, exist_ok=True)
        output_path = _unique_path(destination / f"{_safe_filename(drive_file.name)}.txt")

        request = self.service.files().export_media(fileId=file_id, mimeType=mime_type)
        with FileIO(output_path, "wb") as handle:
            downloader = MediaIoBaseDownload(handle, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        return output_path

    def get_web_url(self, file_id: str) -> str:
        metadata = self.get_file_metadata(file_id)
        return metadata.web_view_link or f"https://drive.google.com/file/d/{file_id}/view"

    def _list_direct_children(self, folder_id: str) -> list[DriveFile]:
        files: list[DriveFile] = []
        page_token: str | None = None
        while True:
            response = (
                self.service.files()
                .list(
                    q=f"'{folder_id}' in parents and trashed = false",
                    fields=f"nextPageToken, files({_file_fields()})",
                    pageToken=page_token,
                    includeItemsFromAllDrives=True,
                    supportsAllDrives=True,
                )
                .execute()
            )
            files.extend(DriveFile.from_api(item) for item in response.get("files", []))
            page_token = response.get("nextPageToken")
            if not page_token:
                return files


def _file_fields() -> str:
    return "id,name,mimeType,size,modifiedTime,webViewLink,parents"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip()
    return cleaned or "drive-file"


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix
    parent = path.parent
    counter = 2
    while True:
        candidate = parent / f"{stem}-{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1
