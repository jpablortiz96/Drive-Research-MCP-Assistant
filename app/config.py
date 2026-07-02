from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Drive Research MCP Assistant"
    database_path: Path = Path("./.data/app.sqlite3")
    chroma_path: Path = Path("./.data/chroma")
    openai_api_key: str | None = Field(default=None)
    openai_embedding_model: str = "text-embedding-3-small"
    openai_answer_model: str = "gpt-4.1-mini"
    answer_engine_mode: str = "auto"
    embedding_provider: str = "auto"
    mock_embedding_dimension: int = 64
    ocr_vision_mode: str = "off"
    max_context_chunks: int = 8
    max_citations: int = 6
    excluded_source_patterns: str = "README*,*_QUERIES*,*.md,DEMO_SCRIPT*,ARCHITECTURE*"
    auto_load_sample_data: bool = True
    sample_project_slug: str = "demo-market-research"
    google_credentials_path: Path = Path("credentials.json")
    google_token_path: Path = Path("token.json")
    google_drive_scopes: str = "https://www.googleapis.com/auth/drive.readonly"
    drive_download_dir: Path = Path("./.data/drive_downloads")
    mcp_require_api_key: bool = False
    mcp_api_key: str | None = None
    mcp_server_name: str = "Drive Research MCP Assistant"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def embedding_provider_name(self) -> str:
        provider = self.embedding_provider.lower()
        if provider == "mock":
            return "mock"
        if provider == "openai":
            return "openai"
        return "openai" if self.openai_api_key else "mock"

    @property
    def answer_engine_name(self) -> str:
        mode = self.answer_engine_mode.lower()
        if mode == "mock":
            return "mock"
        if mode == "openai":
            return "openai" if self.openai_api_key else "mock"
        return "openai" if self.openai_api_key else "mock"

    def ensure_local_directories(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.chroma_path.mkdir(parents=True, exist_ok=True)
        self.drive_download_dir.mkdir(parents=True, exist_ok=True)

    @property
    def drive_scopes(self) -> list[str]:
        return [scope.strip() for scope in self.google_drive_scopes.split(",") if scope.strip()]

    @property
    def source_exclusion_patterns(self) -> list[str]:
        return [
            pattern.strip()
            for pattern in self.excluded_source_patterns.split(",")
            if pattern.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_local_directories()
    return settings
