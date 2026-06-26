#!/usr/bin/env python3
"""
Index the entire KoreVG codebase into ChromaDB collections.

Usage:
    python index_codebase.py          # Full re-index
    python index_codebase.py --reset  # Clear and re-index
"""
import sys
import os
import time
import argparse

sys.path.insert(0, os.path.dirname(__file__))

from config import SOURCES_ROOT, PROJECTS, EXCLUDE_PROJECTS
from indexer.scanner import iter_source_files, read_file
from indexer.chunker import chunk_file
from indexer.store import VectorStore


def main():
    parser = argparse.ArgumentParser(description="Index KoreVG codebase")
    parser.add_argument("--reset", action="store_true", help="Clear existing index first")
    parser.add_argument("--list-projects", action="store_true", help="Show included/excluded projects and exit")
    parser.add_argument("--exclude", nargs="+", help="Additional projects to exclude")
    parser.add_argument("--only", nargs="+", help="Index only these projects")
    args = parser.parse_args()

    # Apply CLI overrides
    projects = PROJECTS
    if args.only:
        projects = args.only
    elif args.exclude:
        projects = [p for p in projects if p not in args.exclude]

    if args.list_projects:
        print("INCLUDED projects:")
        for p in projects:
            print(f"  + {p}")
        print(f"\nEXCLUDED projects (edit .excludes to change):")
        for p in sorted(EXCLUDE_PROJECTS):
            print(f"  - {p}")
        return

    print(f"Source root: {SOURCES_ROOT}")
    print(f"Projects: {len(projects)} (excluded: {len(EXCLUDE_PROJECTS)})")

    store = VectorStore()
    if args.reset:
        print("Resetting all collections...")
        store.reset()

    start = time.time()
    total_files = 0
    total_chunks = 0
    all_chunks = []
    batch_threshold = 200  # flush to DB every N chunks

    for filepath, project, rel_path in iter_source_files():
        content = read_file(filepath)
        if not content:
            continue

        chunks = chunk_file(content, filepath, project, rel_path)
        if chunks:
            all_chunks.extend(chunks)
            total_files += 1
            total_chunks += len(chunks)

            if len(all_chunks) >= batch_threshold:
                _flush(store, all_chunks, total_files, total_chunks)
                all_chunks = []

    # Final flush
    if all_chunks:
        _flush(store, all_chunks, total_files, total_chunks)

    elapsed = time.time() - start
    print(f"\nDone! Indexed {total_files} files → {total_chunks} chunks in {elapsed:.1f}s")
    print("\nCollection stats:")
    for name in ["functions", "modules", "configs", "logger_patterns", "routes", "documentation", "architecture"]:
        try:
            col = store.get_collection(name)
            print(f"  {name}: {col.count()} documents")
        except Exception:
            print(f"  {name}: (empty)")


def _flush(store, chunks, total_files, total_chunks):
    """Flush accumulated chunks to vector store."""
    stats = store.add_chunks(chunks)
    print(f"  [{total_files} files, {total_chunks} chunks] flushed: {stats}")


if __name__ == "__main__":
    main()
