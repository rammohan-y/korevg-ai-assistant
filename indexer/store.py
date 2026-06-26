"""
ChromaDB store — manages multiple collections for different chunk types.
"""
import chromadb
from config import CHROMA_PATH
from indexer.embedder import OllamaEmbeddingFunction

COLLECTIONS = {
    "functions": "Function and method definitions with context",
    "modules": "Module summaries — imports, exports, purpose",
    "configs": "Configuration files, env vars, docker, package.json",
    "logger_patterns": "Logger calls with surrounding context for debugging",
    "routes": "HTTP/API route definitions",
    "documentation": "README, markdown docs, inline documentation",
    "architecture": "Inter-service dependencies, call flows, class definitions",
}


class VectorStore:
    def __init__(self):
        self.client = chromadb.PersistentClient(path=CHROMA_PATH)
        self.embed_fn = OllamaEmbeddingFunction()
        self._collections = {}

    def get_collection(self, name):
        if name not in self._collections:
            self._collections[name] = self.client.get_or_create_collection(
                name=name,
                embedding_function=self.embed_fn,
                metadata={"description": COLLECTIONS.get(name, "")},
            )
        return self._collections[name]

    def reset(self):
        """Delete all collections and start fresh."""
        for name in COLLECTIONS:
            try:
                self.client.delete_collection(name)
            except Exception:
                pass
        self._collections = {}

    def add_chunks(self, chunks, batch_size=50):
        """Add chunks to appropriate collections in batches."""
        # Group by target collection
        grouped = {}
        for chunk in chunks:
            col_name = _route_chunk(chunk["type"])
            grouped.setdefault(col_name, []).append(chunk)

        import hashlib

        stats = {}
        for col_name, col_chunks in grouped.items():
            collection = self.get_collection(col_name)
            for i in range(0, len(col_chunks), batch_size):
                batch = col_chunks[i:i + batch_size]

                # Build unique IDs using content + filepath + index
                documents = []
                metadatas = []
                ids = []
                seen_ids = set()

                for j, chunk in enumerate(batch):
                    hash_input = f"{chunk['rel_path']}:{chunk['content']}:{j}"
                    chunk_id = f"{col_name}_{hashlib.md5(hash_input.encode()).hexdigest()[:16]}"
                    if chunk_id in seen_ids:
                        chunk_id += f"_{j}"
                    seen_ids.add(chunk_id)
                    documents.append(chunk["content"])
                    metadatas.append(_build_metadata(chunk))
                    ids.append(chunk_id)

                collection.upsert(documents=documents, metadatas=metadatas, ids=ids)

            stats[col_name] = len(col_chunks)

        return stats

    def query(self, collection_name, query_text, n_results=5, where=None):
        """Query a specific collection."""
        collection = self.get_collection(collection_name)
        kwargs = {"query_texts": [query_text], "n_results": n_results}
        if where:
            kwargs["where"] = where
        return collection.query(**kwargs)

    def query_all(self, query_text, n_results=3):
        """Query all collections and merge results."""
        all_results = []
        for col_name in COLLECTIONS:
            try:
                results = self.query(col_name, query_text, n_results=n_results)
                if results["documents"] and results["documents"][0]:
                    for doc, meta, dist in zip(
                        results["documents"][0],
                        results["metadatas"][0],
                        results["distances"][0],
                    ):
                        all_results.append({
                            "document": doc,
                            "metadata": meta,
                            "distance": dist,
                            "collection": col_name,
                        })
            except Exception:
                continue

        all_results.sort(key=lambda x: x["distance"])
        return all_results


def _route_chunk(chunk_type):
    """Map chunk type to collection name."""
    mapping = {
        "function": "functions",
        "class": "architecture",
        "architecture": "architecture",
        "module_summary": "modules",
        "config": "configs",
        "logger_pattern": "logger_patterns",
        "route": "routes",
        "documentation": "documentation",
        "dependency": "architecture",
    }
    return mapping.get(chunk_type, "functions")


def _build_metadata(chunk):
    """Build ChromaDB-compatible metadata (strings/ints/floats only)."""
    meta = {
        "type": chunk["type"],
        "project": chunk["project"],
        "rel_path": chunk["rel_path"],
    }
    for key in ("name", "level", "method", "subtype", "section", "start_line", "end_line", "line_number",
                "parent_id", "header_1", "header_2", "header_3"):
        if key in chunk:
            meta[key] = chunk[key]
    # Store parent_content for parent-child retrieval (full section for LLM context)
    if "parent_content" in chunk:
        meta["parent_content"] = chunk["parent_content"][:4000]  # ChromaDB string limit safety
    return meta
