from app.drive.client import GOOGLE_DOC_MIME_TYPE, DriveFile, GoogleDriveClient


class FakeFilesResource:
    def list(self, **kwargs):
        self.kwargs = kwargs
        return self

    def execute(self):
        return {
            "files": [
                {
                    "id": "txt-1",
                    "name": "notes.txt",
                    "mimeType": "text/plain",
                    "size": "123",
                    "modifiedTime": "2026-07-01T00:00:00Z",
                    "webViewLink": "https://drive.google.com/file/d/txt-1/view",
                    "parents": ["folder-1"],
                }
            ]
        }


class FakeDriveService:
    def __init__(self) -> None:
        self.files_resource = FakeFilesResource()

    def files(self):
        return self.files_resource


def test_drive_file_support_detection() -> None:
    google_doc = DriveFile.from_api(
        {
            "id": "doc-1",
            "name": "Research Doc",
            "mimeType": GOOGLE_DOC_MIME_TYPE,
            "modifiedTime": "2026-07-01T00:00:00Z",
        }
    )
    image = DriveFile.from_api(
        {
            "id": "image-1",
            "name": "scan.png",
            "mimeType": "image/png",
        }
    )

    assert google_doc.is_supported is True
    assert google_doc.source_type == "google_doc"
    assert google_doc.export_mime_type == "text/plain"
    assert image.is_supported is True
    assert image.source_type == "image_ocr"


def test_mock_client_lists_files() -> None:
    client = GoogleDriveClient(service=FakeDriveService())

    files = client.list_files_in_folder("folder-1", recursive=False)

    assert len(files) == 1
    assert files[0].id == "txt-1"
    assert files[0].is_supported is True
