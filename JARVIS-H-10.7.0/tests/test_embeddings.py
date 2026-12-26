from types import SimpleNamespace
import pytest
from core.memory.embeddings import EmbeddingService


class FakeEmbeddings:
    def create(self, **kwargs):
        return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0,0.0,0.0])])


class FakeClient:
    embeddings=FakeEmbeddings()


def test_cosine_handles_identical_orthogonal_and_invalid_vectors():
    assert EmbeddingService.cosine([1,0],[1,0]) == pytest.approx(1.0)
    assert EmbeddingService.cosine([1,0],[0,1]) == pytest.approx(0.0)
    assert EmbeddingService.cosine([1],[1,2]) == 0.0
    assert EmbeddingService.cosine([float('nan')],[1]) == 0.0


def test_embedding_service_returns_vector_and_hash():
    service=EmbeddingService(FakeClient(), dimension=768, enabled=True, base_url='http://127.0.0.1:11434/v1')
    assert service.embed('hola') == [1.0,0.0,0.0]
    assert service.dimension == 3
    assert len(service.hash_text('hola')) == 64


def test_embedding_service_blocks_remote_provider_by_default():
    service=EmbeddingService(FakeClient(), enabled=True, base_url='https://example.com/v1', require_local=True)
    assert service.enabled is False
    assert service.embed('hola') is None
    assert service.last_error == 'remote_provider_blocked_by_local_only_policy'


def test_embedding_service_falls_back_when_provider_fails():
    class Broken:
        class embeddings:
            @staticmethod
            def create(**kwargs): raise RuntimeError('offline')
    service=EmbeddingService(Broken(), enabled=True, base_url='http://localhost:11434/v1')
    assert service.embed('hola') is None
    assert service.last_error == 'RuntimeError'
