from collections.abc import Sequence
from hashlib import sha256
from math import sqrt
from typing import Protocol

from openai import OpenAI

from app.config import Settings, get_settings


class EmbeddingProvider(Protocol):
    name: str
    model: str
    dimensions: int

    @property
    def profile_id(self) -> str:
        ...

    def embed_query(self, text: str) -> list[float]:
        ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        ...


class MockEmbeddingProvider:
    name = "mock"
    model = "mock-hashing"

    def __init__(self, dimensions: int = 64) -> None:
        self.dimensions = dimensions

    @property
    def profile_id(self) -> str:
        return f"{self.name}:{self.model}:{self.dimensions}"

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> list[float]:
        tokens = [token.lower() for token in text.split()]
        vector = [0.0] * self.dimensions

        if not tokens:
            return vector

        for token in tokens:
            digest = sha256(token.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += sign

        norm = sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]


class OpenAIEmbeddingProvider:
    name = "openai"

    def __init__(self, *, api_key: str, model: str) -> None:
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.dimensions = _openai_embedding_dimension(model)

    @property
    def profile_id(self) -> str:
        return f"{self.name}:{self.model}:{self.dimensions}"

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self.client.embeddings.create(model=self.model, input=list(texts))
        return [item.embedding for item in response.data]


def get_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    active_settings = settings or get_settings()
    provider = active_settings.embedding_provider.lower()
    if provider == "mock":
        return MockEmbeddingProvider(dimensions=active_settings.mock_embedding_dimension)
    if provider == "openai" and not active_settings.openai_api_key:
        raise RuntimeError("EMBEDDING_PROVIDER=openai requires OPENAI_API_KEY.")
    if provider == "openai" or active_settings.openai_api_key:
        return OpenAIEmbeddingProvider(
            api_key=active_settings.openai_api_key,
            model=active_settings.openai_embedding_model,
        )
    return MockEmbeddingProvider(dimensions=active_settings.mock_embedding_dimension)


def _openai_embedding_dimension(model: str) -> int:
    dimensions_by_model = {
        "text-embedding-3-small": 1536,
        "text-embedding-3-large": 3072,
        "text-embedding-ada-002": 1536,
    }
    return dimensions_by_model.get(model, 1536)
