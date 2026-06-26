# KoreVG AI Assistant — Project Documentation

## Overview

RAG-based knowledge system for the KoreVG VoIP/SIP platform codebase (~32GB, 30+ microservice projects). Uses local models via Ollama for both embeddings and answer generation. This is Phase 1 of a multi-agent architecture.

**GitHub**: https://github.com/rammohan-y/korevg-ai-assistant

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  CLI (cli.py)                                                    │
│    └── Supervisor (orchestrator/supervisor.py)                   │
│          ├── Intent Classifier (query/intent.py)                 │
│          ├── Retriever (query/retriever.py)                      │
│          │     ├── Query Expansion (domain-specific synonyms)    │
│          │     ├── Keyword Boost (hybrid search)                 │
│          │     └── Parent-Child Deduplication                    │
│          ├── Prompt Builder (query/prompts.py)                   │
│          │     └── Parent Content Assembly (full sections→LLM)   │
│          └── LLM Call (deepseek-coder:6.7b via Ollama)           │
│                                                                  │
│  Indexing Pipeline                                               │
│    ├── Scanner (indexer/scanner.py) — walks workspace            │
│    ├── Chunker (indexer/chunker.py) — AST-aware extraction       │
│    ├── Markdown Chunker (indexer/markdown_chunker.py)            │
│    │     └── Hierarchical Parent-Child splitting                 │
│    ├── Embedder (indexer/embedder.py) — nomic-embed-text         │
│    └── Store (indexer/store.py) — 7 ChromaDB collections         │
│                                                                  │
│  Architecture Generator (generate_architecture_docs.py)          │
│    ├── Scans ALL markdown across workspace                       │
│    ├── Generates synthetic docs (call lifecycle, media, logging) │
│    └── Uses hierarchical chunker for parent-child indexing       │
└─────────────────────────────────────────────────────────────────┘
```

## Models

| Model | Purpose | Provider |
|-------|---------|----------|
| `nomic-embed-text` | Embeddings (768 dimensions) | Ollama |
| `deepseek-coder:6.7b-instruct` | Answer generation | Ollama |

## ChromaDB Collections (7)

| Collection | Contents | Source |
|-----------|----------|--------|
| `functions` | Function/method bodies with JSDoc, params, context | Code indexer |
| `modules` | Module summaries (imports, exports, purpose) | Code indexer |
| `configs` | package.json, env vars, docker, yaml, xml configs | Code indexer |
| `logger_patterns` | Every logger.info/warn/error with 3-line context | Code indexer |
| `routes` | Express/HTTP route definitions | Code indexer |
| `documentation` | README sections, inline markdown docs | Code indexer |
| `architecture` | Inter-service flows, call lifecycle, dependencies, FreeSWITCH module workflows | Architecture generator |

## Key Design: Hierarchical Parent-Child Chunking

The core innovation that prevents hallucinations:

```
Markdown File
  └── Split by headers (#, ##, ###)
        └── Each header section = "Parent" (full context, 500-3000 chars)
              └── Split into "Children" (~400 chars each, for embedding)
                    └── Each child stores:
                          - content: context_prefix + child_text (embedded)
                          - parent_content: full parent section (sent to LLM)
                          - header_1, header_2, header_3: hierarchy path
                          - parent_id: UUID for deduplication
```

**At query time:**
- Vector search matches the small child chunk (precise)
- Retriever deduplicates by parent_id (only best child per section)
- Prompt builder sends `parent_content` to LLM (complete context)
- LLM sees full sections with header hierarchy, not disconnected fragments

## File Structure

```
korevg-ai-assistant/
├── config.py                    # Paths, models, project lists, exclusions
├── .excludes                    # Projects to skip (one per line)
├── cli.py                       # Rich terminal interface (REPL + commands)
├── index_codebase.py            # Code indexer entry point (--reset, --only, --exclude)
├── generate_architecture_docs.py # Architecture doc generator + indexer
├── status.py                    # Index status/progress display
├── test_rag.py                  # Unit tests (no LLM calls)
├── requirements.txt             # Python dependencies
├── indexer/
│   ├── scanner.py               # File walker (respects exclusions, SKIP_DIRS)
│   ├── chunker.py               # AST-aware code chunking (JS/TS/Python/C/JSON/YAML/MD)
│   ├── markdown_chunker.py      # Hierarchical parent-child markdown splitting
│   ├── embedder.py              # Ollama nomic-embed-text wrapper for ChromaDB
│   └── store.py                 # ChromaDB multi-collection manager
├── query/
│   ├── intent.py                # Keyword-based intent classifier (6 intents)
│   ├── retriever.py             # Vector search + query expansion + keyword boost
│   └── prompts.py               # Prompt templates + parent content assembly
├── orchestrator/
│   └── supervisor.py            # Main entry: intent → retrieve → prompt → LLM
├── chroma_store/                # ChromaDB persistent data (gitignored)
└── venv/                        # Python virtualenv (gitignored)
```

## Setup on New Machine

### Prerequisites

1. **Ollama** installed and running
2. **Python 3.10+**
3. The KoreVG source workspace checked out at some path

### Steps

```bash
# 1. Clone
git clone https://github.com/rammohan-y/korevg-ai-assistant.git
cd korevg-ai-assistant

# 2. Create virtualenv
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3. Pull required Ollama models
ollama pull nomic-embed-text
ollama pull deepseek-coder:6.7b-instruct

# 4. Set your sources path (if different from default)
export KOREVG_SOURCES="/path/to/your/savg/sources"

# 5. Run code indexer (takes ~30-120 min depending on machine)
python index_codebase.py

# 6. Run architecture indexer (takes ~20-40 min)
python generate_architecture_docs.py

# 7. Verify
python test_rag.py

# 8. Use
python cli.py ask "what is the life cycle of a SIP call"
python cli.py  # interactive REPL mode
```

### REPL Commands

```
/index          — Re-run indexer
/stats          — Show collection counts
/verbose        — Toggle verbose mode (show retrieved docs)
/logs TEXT      — Search logger patterns
/quit           — Exit
```

## What's Been Accomplished

### Phase 1 Complete:
- [x] Multi-language code chunking (JS/TS/Python/C/JSON/YAML/XML/MD/Shell/SQL)
- [x] 7-collection ChromaDB indexing with content-hash dedup
- [x] Intent classification (6 intents: architecture, debug_logs, implement, modify, config, explain)
- [x] Query expansion for domain terms (dead air, lifecycle, tts, recording, etc.)
- [x] Keyword boost (hybrid search — 10% distance reduction per keyword hit, max 50%)
- [x] **Hierarchical parent-child markdown chunking** (eliminates hallucinations)
- [x] Architecture doc generator (scans 341 markdown files + generates 4 synthetic docs)
- [x] Broadened relevance filter (catches STT/TTS/VAD/audio processing docs)
- [x] Parent-content retrieval (vector matches child, LLM sees full parent section)
- [x] Context budget management (MAX_CONTEXT_CHARS=6000, per-doc cap 3000)
- [x] Parent dedup in prompt builder (multiple child hits → one parent section)
- [x] Streaming + non-streaming LLM output
- [x] Unit test suite (7 suites, no LLM needed)

### Index Stats (last run):
- Code index: ~13,225 chunks (functions, modules, configs, logger_patterns, routes, documentation)
- Architecture index: ~4,160 chunks (hierarchical parent-child from 341 markdown docs + 4 generated docs)
- Projects indexed: 22 (from 30+ total, with exclusions)

### Known Issues / Limitations:
- deepseek-coder:6.7b sometimes struggles with complex multi-part questions
- Query expansion is manual keyword mapping (not semantic)
- No re-indexing of only changed files (full re-index required)
- No incremental update — must delete collection and rebuild

## Project Objectives (Full Vision)

The system should enable:

1. **Learning architecture/design** — "how does sbc-inbound route calls", "what is the SIP call lifecycle"
2. **Logger analysis** — "why am I seeing endpoint creation failed", trace call flows via callId
3. **Bug identification** — "what could cause dead air", "why are calls dropping after 30s"
4. **Implementing new features** — "how to add a new verb to feature-server", guided by existing patterns
5. **Modifying existing code** — "modify the call routing logic to support weighted routing"
6. **Self-learning** — system generates docs for undocumented code, re-indexes, improves over time

## Roadmap

### Phase 1 — RAG Knowledge Base (DONE)
- [x] Multi-collection vector store with intelligent chunking
- [x] Hierarchical parent-child markdown indexing
- [x] Intent classification + retrieval + LLM answer generation
- [x] Architecture doc generation from code analysis
- [x] Query expansion and hybrid keyword-vector search
- [x] CLI interface with streaming

### Phase 2 — Multi-Agent Supervisor Architecture
The system evolves from single-model RAG to a supervisor that routes queries to specialized agents:

```
User Query
    │
    ▼
┌─────────────────────────────────────────────┐
│  Supervisor Agent (planner/router)           │
│  Model: DeepSeek R1 (reasoning)              │
│  Job: Decompose query → route to sub-agents  │
│       → synthesize final answer              │
└────────┬───────────┬───────────┬────────────┘
         │           │           │
    ┌────▼───┐  ┌───▼────┐  ┌──▼──────────┐
    │Code    │  │Arch    │  │Debug         │
    │Agent   │  │Agent   │  │Agent         │
    │        │  │        │  │              │
    │Searches│  │Knows   │  │Traces logs,  │
    │funcs,  │  │flows,  │  │correlates    │
    │routes, │  │deps,   │  │errors,       │
    │patterns│  │design  │  │suggests fix  │
    └────────┘  └────────┘  └──────────────┘
```

**Sub-agent roles:**
- **Code Agent** — searches functions, routes, configs. Answers "where is X", "how is Y implemented"
- **Architecture Agent** — knows inter-service flows, call lifecycle, media paths. Answers "how does X connect to Y"
- **Debug Agent** — searches logger patterns, correlates by callId, identifies failure paths. Answers "why is X happening"
- **Implementation Agent** — finds similar patterns, generates code following conventions. Answers "how to add X"
- **Config Agent** — knows env vars, docker, ecosystem configs. Answers "how to configure X"

**Key capabilities to add:**
- [ ] Runtime tools for LLM (function calling — search, read file, grep, git blame)
- [ ] Multi-step planning (decompose complex queries into sub-queries)
- [ ] Agent memory (remember what worked, what didn't across sessions)
- [ ] Confidence scoring (agent knows when it's unsure, asks for clarification)

### Phase 3 — Runtime Integration
- [ ] Runtime log ingestion (tail live PM2/docker logs → index in real-time)
- [ ] Live call tracing (correlate logs by callId across services)
- [ ] Incident analysis ("5 calls failed in last 10 min, what's common")
- [ ] Alert-triggered investigation (on-call assistant)

### Phase 4 — Self-Learning Loop
- [ ] Auto-documentation generator (analyze undocumented code → generate MD → re-index)
- [ ] Knowledge gap detection (flag queries with no good context)
- [ ] User correction feedback loop (wrong answers → new docs)
- [ ] Periodic re-scan for changed/new files (git hooks or cron)
- [ ] Quality scoring (confidence: auto-generated vs verified by human)

### Infrastructure Upgrades
- [ ] vLLM for faster inference (batched requests, continuous batching)
- [ ] Larger models on M5 MacBook (deepseek-coder-33B, or 70B Q4 quantized)
- [ ] Incremental indexing (git diff → only re-index changed files)
- [ ] MCP server integration (expose as tool to other agents/IDEs)
- [ ] Web UI (beyond CLI — for team use)

## Configuration Reference

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `KOREVG_SOURCES` | `/home/rammohanyadavalli/Downloads/savg/sources` | Root of the KoreVG workspace |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama API endpoint |

### Key Constants

| File | Constant | Value | Purpose |
|------|----------|-------|---------|
| `config.py` | `MAX_FILE_SIZE` | 100KB | Skip files larger than this |
| `embedder.py` | `MAX_CHARS` | 2000 | Truncation for embedding input |
| `prompts.py` | `MAX_CONTEXT_CHARS` | 6000 | Total context budget for LLM prompt |
| `markdown_chunker.py` | `CHILD_CHUNK_SIZE` | 400 | Child chunk target size |
| `markdown_chunker.py` | `CHILD_OVERLAP` | 50 | Overlap between child chunks |
| `generate_architecture_docs.py` | size limit | 50KB | Skip markdown files > 50KB |
| `generate_architecture_docs.py` | depth limit | 2 | Max directory depth for doc scan |

### LLM Parameters (supervisor.py)

| Parameter | Value |
|-----------|-------|
| `temperature` | 0.3 |
| `num_ctx` | 8192 |
| `stream` | configurable |

## Bugs Fixed During Development

1. **Embedding context overflow** — nomic-embed-text 500 error → added MAX_CHARS=2000 truncation with fallback to 1000
2. **ChromaDB duplicate IDs** — content-only MD5 collided → changed to `rel_path:content:index` hash
3. **Architecture chunks misrouted to `functions`** — missing `"architecture"` key in routing map
4. **Control flow indexed as functions** — `if/for/while/switch` matched func regex → added CONTROL_FLOW exclusion set
5. **LLM hallucination (SIPREC in normal flow)** — naive chunking mixed optional flows into main flow → solved with hierarchical parent-child chunking
6. **CLI hung for 16 minutes** — 18K char context for 8K token model → added MAX_CONTEXT_CHARS budget
7. **status.py counts exceeding targets** — misrouted architecture docs inflating function counts
