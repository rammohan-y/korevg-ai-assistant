"""
Embedding via Ollama nomic-embed-text — called by ChromaDB as a custom embedding function.
"""
import ollama
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from config import OLLAMA_HOST, EMBED_MODEL


class OllamaEmbeddingFunction(EmbeddingFunction):
    """ChromaDB-compatible embedding function using Ollama."""

    MAX_CHARS = 2000  # nomic-embed-text context is ~8192 tokens; ~2000 chars is safe

    def __init__(self, model=EMBED_MODEL, host=OLLAMA_HOST):
        self.model = model
        self.client = ollama.Client(host=host)

    def __call__(self, input: Documents) -> Embeddings:
        embeddings = []
        for doc in input:
            text = doc[:self.MAX_CHARS] if len(doc) > self.MAX_CHARS else doc
            try:
                response = self.client.embeddings(model=self.model, prompt=text)
                embeddings.append(response["embedding"])
            except Exception:
                # If still too long, truncate more aggressively
                text = doc[:1000]
                response = self.client.embeddings(model=self.model, prompt=text)
                embeddings.append(response["embedding"])
        return embeddings
