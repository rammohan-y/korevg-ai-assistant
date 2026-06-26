"""
Retriever — fetches relevant chunks from ChromaDB based on classified intent.
Applies collection-specific strategies and reranking.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from indexer.store import VectorStore


QUERY_EXPANSIONS = {
    "life cycle": "inbound call flow INVITE BYE signaling",
    "lifecycle": "inbound call flow INVITE BYE signaling",
    "dead air": "RTP media no audio rtpengine codec SDP",
    "one way audio": "RTP media rtpengine NAT asymmetric",
    "no audio": "RTP media rtpengine codec SDP offer answer",
    "call drops": "BYE timeout session timer disconnect",
    "call dropping": "BYE timeout session timer disconnect",
    "transcript": "transcribe STT speech-to-text mod_google_transcribe media_bug audio_fork",
    "transcription": "transcribe STT speech-to-text mod_google_transcribe media_bug",
    "tts": "text-to-speech synthesis speech_feed_tts mod_google_tts mod_elevenlabs_tts",
    "text to speech": "TTS synthesis speech_feed_tts mod_google_tts audio playback",
    "recording": "SIPREC mod_audio_fork media_bug record pcap wav",
    "plays": "playback audio TTS speech play_file mod_dub",
    "stream": "streaming websocket tts_streaming audio_fork token playout",
}


class Retriever:
    def __init__(self):
        self.store = VectorStore()

    def _expand_query(self, query):
        """Expand ambiguous terms with domain-specific synonyms."""
        query_lower = query.lower()
        expansions = []
        for trigger, expansion in QUERY_EXPANSIONS.items():
            if trigger in query_lower:
                expansions.append(expansion)
        if expansions:
            return query + " " + " ".join(expansions)
        return query

    def retrieve(self, query, intent_info):
        """Retrieve relevant documents based on intent classification."""
        query = self._expand_query(query)
        collections = intent_info["collections"]
        n_results = intent_info["n_results"]
        results = []

        for col_name in collections:
            try:
                col_results = self.store.query(col_name, query, n_results=n_results)
                if col_results["documents"] and col_results["documents"][0]:
                    for doc, meta, dist in zip(
                        col_results["documents"][0],
                        col_results["metadatas"][0],
                        col_results["distances"][0],
                    ):
                        results.append({
                            "document": doc,
                            "metadata": meta,
                            "distance": dist,
                            "collection": col_name,
                            # Parent-child: use full parent section for LLM context
                            "parent_content": meta.get("parent_content", ""),
                        })
            except Exception as e:
                continue

        # Boost results that contain exact query terms (hybrid keyword matching)
        query_terms = [t.lower() for t in query.split() if len(t) > 3]
        for r in results:
            doc_lower = r["document"].lower()
            keyword_hits = sum(1 for t in query_terms if t in doc_lower)
            # Reduce distance for keyword matches (boost relevance)
            r["distance"] = r["distance"] * (1.0 - 0.1 * min(keyword_hits, 5))

        # Sort by distance (lower = more relevant)
        results.sort(key=lambda x: x["distance"])

        # Deduplicate — same parent section or same file+function shouldn't appear twice
        seen = set()
        seen_parents = set()
        deduped = []
        for r in results:
            # Parent-child dedup: only keep best-scoring child per parent
            parent_id = r["metadata"].get("parent_id", "")
            if parent_id:
                if parent_id in seen_parents:
                    continue
                seen_parents.add(parent_id)
                deduped.append(r)
                continue

            # Legacy dedup for non-parent-child chunks
            key = (r["metadata"].get("rel_path", ""), r["metadata"].get("name", ""), r["metadata"].get("line_number", ""))
            if key not in seen:
                seen.add(key)
                deduped.append(r)

        # Return top results (cap at reasonable context size)
        max_results = min(n_results * 2, 15)
        return deduped[:max_results]

    def retrieve_by_project(self, query, project, n_results=5):
        """Retrieve from a specific project only."""
        results = []
        for col_name in ["functions", "modules", "configs", "architecture"]:
            try:
                col_results = self.store.query(
                    col_name, query, n_results=n_results,
                    where={"project": project}
                )
                if col_results["documents"] and col_results["documents"][0]:
                    for doc, meta, dist in zip(
                        col_results["documents"][0],
                        col_results["metadatas"][0],
                        col_results["distances"][0],
                    ):
                        results.append({
                            "document": doc,
                            "metadata": meta,
                            "distance": dist,
                            "collection": col_name,
                        })
            except Exception:
                continue

        results.sort(key=lambda x: x["distance"])
        return results[:n_results * 2]

    def retrieve_logs(self, query, level=None, n_results=10):
        """Specialized retrieval for log analysis."""
        where = {"level": level} if level else None
        try:
            results = self.store.query("logger_patterns", query, n_results=n_results, where=where)
            if results["documents"] and results["documents"][0]:
                return [
                    {"document": doc, "metadata": meta, "distance": dist, "collection": "logger_patterns"}
                    for doc, meta, dist in zip(
                        results["documents"][0],
                        results["metadatas"][0],
                        results["distances"][0],
                    )
                ]
        except Exception:
            pass
        return []
