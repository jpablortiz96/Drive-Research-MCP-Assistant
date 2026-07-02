from pathlib import Path

from app import db
from app.config import Settings, get_settings
from app.drive.client import GOOGLE_DOC_EXPORT_MIME_TYPE, DriveFile, GoogleDriveClient
from app.extractors.base import ExtractedDocument, TextExtractor
from app.extractors.docx import DocxExtractor
from app.extractors.google_docs import GoogleDocsExtractor
from app.extractors.image_ocr import ImageOcrExtractor
from app.extractors.pdf import PdfExtractor
from app.extractors.txt import TxtExtractor
from app.indexing.indexer import Indexer
from app.projects import get_project_by_id
from app.rag.vector_store import ChromaVectorStore
from app.sources import delete_sources, list_sources_for_project

EXTRACTOR_VERSION = "extractors:v3"


class DriveIndexer:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: GoogleDriveClient | None = None,
        indexer: Indexer | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client or GoogleDriveClient(settings=self.settings)
        self.indexer = indexer or Indexer(settings=self.settings)

    def index_folder(
        self,
        *,
        project_id: int,
        drive_folder_id: str,
        recursive: bool = True,
        force_reindex: bool = False,
    ) -> dict[str, object]:
        with db.connection_scope(self.settings) as connection:
            project = get_project_by_id(connection, project_id)
            if project is None:
                raise ValueError(f"Project not found: {project_id}")

        files = self.client.list_files_in_folder(drive_folder_id, recursive=recursive)
        supported_files = [file for file in files if file.is_supported]
        unsupported_files = [file for file in files if not file.is_supported and not file.is_folder]
        indexed_sources: list[dict[str, object]] = []
        errors: list[dict[str, str]] = []
        skipped_files = 0
        indexed_files = 0
        pending_ocr_files = 0
        reindexed_files = (
            self._delete_project_sources_for_force_reindex(project_id, supported_files)
            if force_reindex
            else 0
        )
        embedding_profile_id = self.indexer.embeddings.profile_id

        for drive_file in supported_files:
            checksum = _drive_checksum(drive_file)
            existing_source_ids = self._matching_source_ids(
                project_id=project_id,
                drive_file=drive_file,
            )
            if force_reindex and existing_source_ids:
                self._delete_existing_sources(existing_source_ids)
                reindexed_files += 1
            elif self._already_indexed(project_id=project_id, drive_file=drive_file):
                skipped_files += 1
                continue

            try:
                downloaded_path = self._download_or_export(drive_file)
                extracted = self._extract(drive_file, downloaded_path)
                if extracted.status in {"pending_ocr", "scanned_pdf_pending_ocr"}:
                    pending_ocr_files += 1
                    skipped_files += 1
                    errors.append(
                        {
                            "file_id": drive_file.id,
                            "title": drive_file.name,
                            "message": extracted.status,
                        }
                    )
                    continue

                units = [unit for unit in extracted.text_units() if unit.text.strip()]
                if not units:
                    skipped_files += 1
                    errors.append(
                        {
                            "file_id": drive_file.id,
                            "title": drive_file.name,
                            "message": "No extractable text found.",
                        }
                    )
                    continue

                source_ids: list[int] = []
                for unit_index, unit in enumerate(units):
                    source_type = unit.source_type or drive_file.source_type
                    source_id = self.indexer.index_text_source_for_project(
                        project_id=project_id,
                        title=drive_file.name,
                        text=unit.text,
                        source_type=source_type,
                        mime_type=drive_file.mime_type,
                        origin_url=drive_file.web_view_link,
                        drive_url=drive_file.web_view_link
                        or self.client.get_web_url(drive_file.id),
                        page_number=unit.page_number,
                        drive_file_id=drive_file.id,
                        drive_modified_time=drive_file.modified_time,
                        extractor_version=EXTRACTOR_VERSION,
                        checksum=f"{checksum}:unit:{unit.page_number or unit_index}",
                    )
                    source_ids.append(source_id)
                indexed_files += 1
                indexed_sources.append(
                    {
                        "source_ids": source_ids,
                        "file_id": drive_file.id,
                        "title": drive_file.name,
                        "source_type": units[0].source_type or drive_file.source_type,
                        "drive_url": drive_file.web_view_link
                        or self.client.get_web_url(drive_file.id),
                    }
                )
            except NotImplementedError as exc:
                skipped_files += 1
                errors.append(
                    {
                        "file_id": drive_file.id,
                        "title": drive_file.name,
                        "message": str(exc),
                    }
                )
            except Exception as exc:
                skipped_files += 1
                errors.append(
                    {
                        "file_id": drive_file.id,
                        "title": drive_file.name,
                        "message": f"Indexing failed: {exc}",
                    }
                )

        return {
            "project_id": project_id,
            "drive_folder_id": drive_folder_id,
            "total_files_seen": len(files),
            "supported_files": len(supported_files),
            "indexed_files": indexed_files,
            "reindexed_files": reindexed_files,
            "embedding_profile_id": embedding_profile_id,
            "pending_ocr_files": pending_ocr_files,
            "skipped_files": skipped_files,
            "unsupported_files": len(unsupported_files),
            "errors": errors,
            "indexed_sources": indexed_sources,
        }

    def _download_or_export(self, drive_file: DriveFile) -> Path:
        if drive_file.export_mime_type:
            return self.client.export_google_workspace_file(
                drive_file.id,
                drive_file.export_mime_type or GOOGLE_DOC_EXPORT_MIME_TYPE,
                self.settings.drive_download_dir,
            )
        return self.client.download_file(drive_file.id, self.settings.drive_download_dir)

    def _extract(self, drive_file: DriveFile, path: Path) -> ExtractedDocument:
        extractor = _extractor_for_file(drive_file)
        return extractor.extract(path)

    def _already_indexed(self, *, project_id: int, drive_file: DriveFile) -> bool:
        with db.connection_scope(self.settings) as connection:
            sources = list_sources_for_project(connection, project_id)
        return any(
            source.drive_file_id == drive_file.id
            and source.drive_modified_time == drive_file.modified_time
            and source.embedding_profile_id == self.indexer.embeddings.profile_id
            and source.extractor_version == EXTRACTOR_VERSION
            for source in sources
        )

    def _matching_source_ids(self, *, project_id: int, drive_file: DriveFile) -> list[int]:
        checksum_prefix = _drive_checksum(drive_file)
        with db.connection_scope(self.settings) as connection:
            sources = list_sources_for_project(connection, project_id)
        return [
            source.id
            for source in sources
            if source.drive_file_id == drive_file.id
            or bool(source.checksum and source.checksum.startswith(checksum_prefix))
        ]

    def _delete_existing_sources(self, source_ids: list[int]) -> None:
        vector_store = ChromaVectorStore(self.settings)
        for source_id in source_ids:
            vector_store.delete_by_source(source_id=source_id)
        with db.connection_scope(self.settings) as connection:
            delete_sources(connection, source_ids)

    def _delete_project_sources_for_force_reindex(
        self,
        project_id: int,
        supported_files: list[DriveFile],
    ) -> int:
        with db.connection_scope(self.settings) as connection:
            sources = list_sources_for_project(connection, project_id)
            source_ids = [source.id for source in sources]
        if not source_ids:
            return 0

        vector_store = ChromaVectorStore(self.settings)
        vector_store.delete_by_project(project_id=project_id)
        for source_id in source_ids:
            vector_store.delete_by_source(source_id=source_id)
        with db.connection_scope(self.settings) as connection:
            delete_sources(connection, source_ids)
        return len(supported_files)


def _extractor_for_file(drive_file: DriveFile) -> TextExtractor:
    if drive_file.source_type == "text_file":
        return TxtExtractor()
    if drive_file.source_type == "google_doc":
        return GoogleDocsExtractor()
    if drive_file.source_type == "pdf":
        return PdfExtractor()
    if drive_file.source_type == "docx":
        return DocxExtractor()
    if drive_file.source_type == "image_ocr":
        return ImageOcrExtractor()
    raise NotImplementedError(f"Unsupported Drive file type: {drive_file.mime_type}")


def _drive_checksum(drive_file: DriveFile) -> str:
    return f"drive:{drive_file.id}:{drive_file.modified_time or 'unknown'}"
