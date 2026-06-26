#!/usr/bin/env python3
"""Quick status check for the RAG index."""
import sys
import os
import subprocess
sys.path.insert(0, os.path.dirname(__file__))

from indexer.store import VectorStore, COLLECTIONS

store = VectorStore()
total = 0
print("\nRAG Index Status:")
print("─" * 35)
for name in COLLECTIONS:
    try:
        col = store.get_collection(name)
        c = col.count()
        total += c
        print(f"  {name:20s} {c:>6}")
    except Exception:
        print(f"  {name:20s}      0")
print("─" * 35)
print(f"  {'TOTAL':20s} {total:>6}")

# Calculate targets dynamically
from indexer.scanner import iter_source_files, read_file
from indexer.chunker import chunk_file
from generate_architecture_docs import find_all_docs, extract_architecture_sections

code_target = 0
for filepath, project, rel_path in iter_source_files():
    content = read_file(filepath)
    if content:
        code_target += len(chunk_file(content, filepath, project, rel_path))

arch_sections = []
for doc_path in find_all_docs():
    arch_sections.extend(extract_architecture_sections(doc_path))
arch_target = len(arch_sections) + 17  # generated docs add ~17 sections

overall_target = code_target + arch_target

arch_count = 0
try:
    arch_count = store.get_collection("architecture").count()
except Exception:
    pass
code_count = total - arch_count

pct = total * 100 // overall_target if overall_target > 0 else 100
bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
print(f"\n  Progress: [{bar}] {pct}% ({total}/{overall_target})")
print(f"  Code index:         {code_count}/{code_target}")
print(f"  Architecture index: {arch_count}/{arch_target}")

# Check if any indexer is still running
r1 = subprocess.run(["pgrep", "-f", "index_codebase"], capture_output=True)
r2 = subprocess.run(["pgrep", "-f", "generate_architecture_docs"], capture_output=True)
if r1.returncode == 0:
    print("  Status: ⏳ Code indexer running...")
elif r2.returncode == 0:
    print("  Status: ⏳ Architecture indexer running...")
else:
    print("  Status: ✅ No indexer running")