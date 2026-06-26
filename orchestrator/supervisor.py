"""
Supervisor orchestrator — the main brain that:
1. Classifies user intent
2. Retrieves relevant context from the right collections
3. Builds an optimized prompt
4. Calls the LLM
5. Formats the response
"""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import ollama
from config import OLLAMA_HOST, LLM_MODEL
from query.intent import classify_intent
from query.retriever import Retriever
from query.prompts import build_prompt


class Supervisor:
    def __init__(self, model=None):
        self.model = model or LLM_MODEL
        self.client = ollama.Client(host=OLLAMA_HOST)
        self.retriever = Retriever()

    def ask(self, query, stream=False, verbose=False):
        """Process a user query end-to-end."""
        # Step 1: Classify intent
        intent_info = classify_intent(query)
        if verbose:
            print(f"  Intent: {intent_info['intent']} (confidence: {intent_info['confidence']})")
            print(f"  Collections: {intent_info['collections']}")

        # Step 2: Retrieve relevant context
        start = time.time()
        retrieved = self.retriever.retrieve(query, intent_info)
        retrieval_time = time.time() - start
        if verbose:
            print(f"  Retrieved: {len(retrieved)} documents in {retrieval_time:.2f}s")
            for r in retrieved[:3]:
                print(f"    - {r['metadata'].get('rel_path', '?')} [{r['collection']}] dist={r['distance']:.3f}")

        if not retrieved:
            return {
                "answer": "No relevant code found in the index. Try re-indexing or rephrasing.",
                "intent": intent_info,
                "sources": [],
            }

        # Step 3: Build prompt
        system_prompt, user_prompt = build_prompt(query, intent_info, retrieved)

        # Step 4: Call LLM
        if stream:
            return self._stream_response(system_prompt, user_prompt, intent_info, retrieved)

        start = time.time()
        response = self.client.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            options={"temperature": 0.3, "num_ctx": 8192},
        )
        llm_time = time.time() - start
        if verbose:
            print(f"  LLM response in {llm_time:.1f}s")

        return {
            "answer": response["message"]["content"],
            "intent": intent_info,
            "sources": [
                {"file": r["metadata"].get("rel_path", ""), "collection": r["collection"], "distance": r["distance"]}
                for r in retrieved
            ],
            "timing": {"retrieval": retrieval_time, "llm": llm_time},
        }

    def _stream_response(self, system_prompt, user_prompt, intent_info, retrieved):
        """Stream LLM response token by token."""
        stream = self.client.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            options={"temperature": 0.3, "num_ctx": 8192},
            stream=True,
        )

        full_response = []
        for chunk in stream:
            token = chunk["message"]["content"]
            full_response.append(token)
            yield token

        # After streaming completes, yield metadata
        yield None  # sentinel
        yield {
            "intent": intent_info,
            "sources": [
                {"file": r["metadata"].get("rel_path", ""), "collection": r["collection"]}
                for r in retrieved
            ],
        }

    def ask_about_logs(self, log_text, level=None, verbose=False):
        """Specialized method for log analysis."""
        # Search for similar log patterns
        retrieved = self.retriever.retrieve_logs(log_text, level=level)

        if not retrieved:
            # Fall back to general search
            intent_info = classify_intent(f"debug log error: {log_text}")
            retrieved = self.retriever.retrieve(log_text, intent_info)

        intent_info = {
            "intent": "debug_logs",
            "collections": ["logger_patterns", "functions"],
            "n_results": 10,
            "prompt_template": "debug",
            "confidence": 10,
        }

        system_prompt, user_prompt = build_prompt(
            f"Analyze this log output and help diagnose the issue:\n{log_text}",
            intent_info,
            retrieved,
        )

        response = self.client.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            options={"temperature": 0.2, "num_ctx": 8192},
        )

        return {
            "answer": response["message"]["content"],
            "intent": intent_info,
            "sources": [
                {"file": r["metadata"].get("rel_path", ""), "collection": r["collection"]}
                for r in retrieved
            ],
        }
