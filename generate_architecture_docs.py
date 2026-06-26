#!/usr/bin/env python3
"""
Generate architecture documents from existing docs and dependency analysis.

NO LLM calls — pure code analysis + existing documentation extraction.
Produces structured architecture chunks and indexes them into ChromaDB.

Usage:
    python generate_architecture_docs.py          # Generate and index
    python generate_architecture_docs.py --dry-run  # Preview what would be generated
"""
import sys
import os
import re
import json
import argparse
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))

from config import SOURCES_ROOT, PROJECTS, EXCLUDE_PROJECTS

# ---- Architecture doc sources ----
# We scan ALL projects (including excluded ones) for docs, since
# components like FreeSWITCH, drachtio, rtpengine have valuable
# architecture info even if we don't index their source code.

ARCHITECTURE_DOC_PATTERNS = [
    "**/README.md",
    "**/CLAUDE.md",
    "**/*ARCHITECTURE*",
    "**/*DESIGN*",
    "**/*GUIDE*",
]


def find_all_docs():
    """Find all markdown docs across the entire sources folder."""
    docs = []
    for root, dirs, files in os.walk(SOURCES_ROOT):
        # Skip deep nesting and irrelevant dirs
        rel = os.path.relpath(root, SOURCES_ROOT)
        depth = rel.count(os.sep)
        if depth > 2:
            dirs.clear()
            continue
        skip = {"node_modules", ".git", "dist", "build", "venv", ".venv"}
        dirs[:] = [d for d in dirs if d not in skip]

        for fname in files:
            if fname.endswith(".md"):
                full_path = os.path.join(root, fname)
                if os.path.getsize(full_path) < 50000:  # skip huge files
                    docs.append(full_path)
    return docs


def extract_architecture_sections(filepath):
    """Extract architecture-relevant sections from a markdown file."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except (OSError, IOError):
        return []

    rel_path = os.path.relpath(filepath, SOURCES_ROOT)
    project = rel_path.split(os.sep)[0] if os.sep in rel_path else "root"

    sections = []

    # Split by headers
    parts = re.split(r"^(#{1,3}\s+.+)$", content, flags=re.MULTILINE)

    current_header = os.path.basename(filepath).replace(".md", "")
    current_body = ""

    for part in parts:
        if re.match(r"^#{1,3}\s+", part):
            if current_body.strip() and _is_architecture_relevant(current_header, current_body):
                sections.append({
                    "source": rel_path,
                    "project": project,
                    "section": current_header,
                    "content": current_body.strip(),
                })
            current_header = part.strip("# \n")
            current_body = ""
        else:
            current_body += part

    # Last section
    if current_body.strip() and _is_architecture_relevant(current_header, current_body):
        sections.append({
            "source": rel_path,
            "project": project,
            "section": current_header,
            "content": current_body.strip(),
        })

    return sections


def _is_architecture_relevant(header, body):
    """Check if a section contains architecture/design info worth indexing."""
    header_lower = header.lower()
    architecture_headers = {
        "architecture", "overview", "design", "flow", "how it works",
        "tech stack", "features", "components", "prerequisites",
        "key files", "key dependencies", "routing", "media",
        "sip", "rtp", "call", "lifecycle", "sequence",
        "workflow", "pipeline", "module", "interface", "callback",
        "speech", "transcri", "tts", "stt", "synthesis", "audio",
        "vad", "streaming", "websocket", "fork",
    }
    if any(kw in header_lower for kw in architecture_headers):
        return True

    # Check body for architecture keywords
    body_lower = body.lower()
    arch_keywords = [
        "sip", "rtp", "invite", "bye", "drachtio", "freeswitch",
        "rtpengine", "b2bua", "proxy", "media", "codec",
        "redis", "mysql", "webhook", "middleware", "route",
        "inbound", "outbound", "feature server", "call flow",
        "transcribe", "tts", "stt", "speech", "synthesis",
        "audio_fork", "media_bug", "mod_", "websocket",
        "sample rate", "pcm", "resampl", "vendor",
    ]
    matches = sum(1 for kw in arch_keywords if kw in body_lower)
    return matches >= 3


def build_dependency_graph():
    """Build inter-project dependency graph from package.json files."""
    graph = defaultdict(set)

    for project in os.listdir(SOURCES_ROOT):
        pkg_path = os.path.join(SOURCES_ROOT, project, "package.json")
        if not os.path.exists(pkg_path):
            continue
        try:
            with open(pkg_path) as f:
                pkg = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue

        deps = set()
        for dep_type in ("dependencies", "devDependencies"):
            if dep_type in pkg:
                deps.update(pkg[dep_type].keys())

        # Map npm package names back to local projects
        for dep in deps:
            dep_lower = dep.lower()
            # @jambonz/* packages
            if dep.startswith("@jambonz/"):
                local_name = dep.replace("@jambonz/", "")
                # Try common variations
                for candidate in [local_name, f"jambonz-{local_name}", f"korevg-{local_name}"]:
                    if os.path.isdir(os.path.join(SOURCES_ROOT, candidate)):
                        graph[project].add(candidate)
                        break
            # @korevg/* packages
            elif dep.startswith("@korevg/"):
                local_name = dep.replace("@korevg/", "korevg-")
                if os.path.isdir(os.path.join(SOURCES_ROOT, local_name)):
                    graph[project].add(local_name)
            # drachtio packages
            elif "drachtio" in dep_lower:
                if os.path.isdir(os.path.join(SOURCES_ROOT, "drachtio-server")):
                    graph[project].add("drachtio-server")

    return dict(graph)


def generate_system_overview(dep_graph, arch_sections):
    """Generate a high-level system overview document."""
    doc = """# KoreVG Voice Gateway — System Architecture Overview

## Component Map

The KoreVG Voice Gateway is a SIP/VoIP platform built on microservices:

### SBC Layer (Session Border Controllers)
- **sbc-inbound** — Receives SIP INVITEs from carriers/trunks/devices, authenticates, enforces call limits, proxies to feature servers
- **sbc-outbound** — Handles outbound calls from feature servers to carriers/SIP endpoints/Teams/WebRTC
- **sbc-call-router** — Routes calls to available feature server instances
- **sbc-sip-sidecar** — SIP registration handling (REGISTER, OPTIONS ping)
- **sbc-rtpengine-sidecar** — Manages rtpengine instances, DTMF event relay

### Media Layer
- **FreeSWITCH** — Media server for RTP processing, transcoding, speech-to-text, text-to-speech, conferencing
- **rtpengine** — Kernel-space RTP proxy for media relay, SRTP/DTLS termination, codec transcoding

### Signaling Layer
- **drachtio-server** — SIP stack (sofia-sip based), provides SIP UA functionality to Node.js apps via TCP control socket

### Application Layer
- **jambonz-feature-server** — Call orchestration engine. Executes verbs (say, play, gather, dial, llm, transcribe), manages webhooks, speech vendor integration
- **jambonz-api-server** — REST API for provisioning accounts, carriers, applications, phone numbers
- **jambonz-webapp** — Admin UI (React)

### Supporting Services
- **korevg-extensions** — Privacy redaction, FreeSWITCH failover, transcript encryption
- **korevg-db-helpers** — MySQL data access layer (accounts, carriers, LCR, gateways)
- **korevg-speech-utils** — Multi-vendor speech integration (AWS, Google, Azure, Deepgram, ElevenLabs)
- **korevg-observability** — Runtime instrumentation, InfluxDB metrics
- **korevg-time-series** — InfluxDB write client for CDRs and metrics
- **korevg-node** — Shared Node.js SDK/utilities
- **korevg-verb-specifications** — Verb schema definitions and validation

### Infrastructure
- **MySQL** — Configuration database (accounts, carriers, gateways, applications, phone numbers)
- **Redis** — Real-time state (active calls, registrations, call limits, FreeSWITCH failover state)
- **InfluxDB** — Time-series metrics and CDRs
"""

    # Add dependency relationships
    if dep_graph:
        doc += "\n## Inter-Service Dependencies\n\n"
        for project, deps in sorted(dep_graph.items()):
            if deps:
                dep_list = ", ".join(sorted(deps))
                doc += f"- **{project}** depends on: {dep_list}\n"

    return doc


def generate_sip_call_lifecycle():
    """Generate the SIP call lifecycle document from known architecture."""
    return """# SIP Call Lifecycle in KoreVG

## SIP Call Lifecycle — Inbound Call Flow (Carrier → Platform → Application)

This is the standard SIP call lifecycle for an inbound voice call in KoreVG. This describes the complete life cycle of a SIP call from INVITE to BYE.

```
Carrier/Trunk                SBC Layer                    Application Layer              Media
    │                           │                              │                          │
    │──── INVITE ──────────────►│ sbc-inbound                  │                          │
    │                           │  ├─ authenticate (digest/IP) │                          │
    │                           │  ├─ lookup account/DID       │                          │
    │                           │  ├─ check call limits        │                          │
    │                           │  ├─ allocate rtpengine       │                          │
    │                           │  │                           │                          │
    │                           │──┼── sbc-call-router ────────┤                          │
    │                           │  │   (select feature-server) │                          │
    │                           │  │                           │                          │
    │                           │──┼───── INVITE ─────────────►│ jambonz-feature-server   │
    │                           │  │                           │  ├─ connect to FreeSWITCH│──►FreeSWITCH
    │                           │  │                           │  ├─ create endpoint      │   (media)
    │                           │  │                           │  ├─ webhook to app       │
    │                           │  │                           │  ├─ execute verbs        │
    │◄── 200 OK ───────────────┤◄─┼───── 200 OK ─────────────┤  │  (say/play/gather/    │
    │                           │  │                           │  │   dial/transcribe/llm)│
    │══════ RTP (audio) ═══════╪══╪═══════════════════════════╪══╪═══════════════════════╪══►rtpengine
    │                           │  │                           │  │                       │   (media proxy)
    │                           │  │                           │  │                       │
    │──── BYE ─────────────────►│──┼───── BYE ────────────────►│  ├─ cleanup             │
    │                           │  │                           │  ├─ write CDR            │
    │◄── 200 OK ───────────────┤◄─┼───── 200 OK ─────────────┤  └─ release rtpengine    │
```

## Key Stages

### 1. SIP INVITE Reception (sbc-inbound)
- Carrier sends INVITE to SBC public IP
- sbc-inbound authenticates (IP-based for trunks, digest for devices)
- Looks up DID/phone number → finds account + application
- Checks concurrent call limits (account, service provider level)
- Allocates rtpengine session for media proxy

### 2. Call Routing (sbc-call-router)
- SBC asks call-router which feature-server to send call to
- Router selects based on load balancing / availability
- Returns feature-server SIP address

### 3. Feature Server Processing (jambonz-feature-server)
- Receives INVITE, connects to co-located FreeSWITCH via drachtio-fsmrf
- Creates media endpoint on FreeSWITCH
- Sends webhook to application URL (configured per phone number/application)
- Application returns JSON verbs (say, play, gather, dial, etc.)
- Feature server executes verbs sequentially
- Verb results trigger new webhooks (e.g., gather digits → callback with digits)

### 4. Media Flow
- RTP audio flows: Carrier ↔ rtpengine ↔ FreeSWITCH
- rtpengine handles: NAT traversal, SRTP↔RTP transcoding, codec transcoding
- FreeSWITCH handles: audio playback, recording, speech-to-text, text-to-speech, conferencing

### 5. Call Termination
- Either party sends BYE
- Feature server: kills active verbs, writes CDR to InfluxDB
- SBC: decrements call counters, releases rtpengine session
- rtpengine: frees kernel-space forwarding rules

## Outbound Call Flow (Application → Platform → Carrier)

Initiated via REST API call to jambonz-api-server:
1. API server creates call request in Redis
2. Feature server picks up, creates outbound INVITE
3. sbc-outbound routes INVITE to carrier (via LCR/direct)
4. Same media and verb execution flow as inbound

## Additional Call Flows (not part of the standard SIP call lifecycle)

### FreeSWITCH Failover (triggered only when FreeSWITCH crashes mid-call)

1. Feature server detects ESL connection loss
2. Captures call state (active verbs, transcription, B-leg info)
3. Stores state in Redis with 30s TTL
4. Sends SIP REFER to SBC-inbound
5. SBC-inbound sends new INVITE to healthy feature-server
6. New feature-server restores state from Redis, reconnects media

### SIPREC Recording (optional, only when recording is enabled for a call)

NOTE: SIPREC is NOT part of the standard SIP call lifecycle. It is invoked only when call recording is explicitly configured for an account or application.

1. sbc-inbound forks media via SIPREC INVITE (multipart SIP body)
2. Recording server (or FreeSWITCH) answers SIPREC session
3. Receives both caller + callee RTP streams
4. Records to file / streams to speech-to-text

### Speech-to-Text / Text-to-Speech (handled by feature-server, NOT sbc-inbound)

NOTE: STT/TTS is handled by jambonz-feature-server via FreeSWITCH, never by sbc-inbound.
- Feature-server connects to FreeSWITCH for media processing
- FreeSWITCH integrates with speech vendors (AWS, Google, Azure, Deepgram)
- sbc-inbound only handles SIP signaling and RTP proxying via rtpengine
"""


def generate_media_architecture():
    """Generate media/RTP architecture document."""
    return """# Media Architecture — rtpengine + FreeSWITCH

## Media Path

```
                    Public Internet                     Private Network
                         │                                  │
  Carrier ───── RTP ────►│◄──── rtpengine ────►│◄──── RTP ─── FreeSWITCH
  (G.711/G.729)          │     (kernel-space    │     (always G.711)
                         │      forwarding)     │
  WebRTC ──── SRTP/DTLS─►│                     │
  (Opus/VP8)             │     Transcoding:     │
                         │     Opus→PCMU        │
                         │     SRTP→RTP         │
                         │     ICE/STUN         │
```

## rtpengine Role
- Kernel-space RTP relay (near zero latency)
- SRTP/DTLS termination for WebRTC clients
- Codec transcoding (Opus↔G.711, G.729↔G.711)
- ICE/STUN/TURN handling
- NAT traversal
- Call recording (pcap/wav fork)
- DTMF detection and relay (RFC 2833 ↔ SIP INFO)

## FreeSWITCH Role
- Speech-to-text (ASR) via vendor integrations
- Text-to-speech (TTS) playback
- DTMF collection (gather verb)
- Audio file playback
- Call recording (application-level)
- Conferencing
- Answering machine detection (AMD via ONNX)

## Codec Negotiation
- sbc-inbound: accepts carrier codecs, offers PCMU/PCMA to rtpengine
- rtpengine: transcodes to PCMU for FreeSWITCH side
- sbc-outbound: for WebRTC clients, enables Opus + SRTP + ICE
- G.729 support via JAMBONES_ACCEPT_G729 env var

## Key Environment Variables
- JAMBONES_RTPENGINE_URL — rtpengine ng protocol URL
- JAMBONES_ACCEPT_AND_TRANSCODE — enable codec transcoding
- JAMBONES_ACCEPT_G729 — accept G.729 from carriers
- DTLS_FINGERPRINT — WebRTC DTLS cert fingerprint
"""


def generate_logging_architecture():
    """Generate logging/observability architecture document."""
    return """# Logging & Observability Architecture

## Logging Stack
- **Pino** v10 — structured JSON logging across all Node.js services
- **Log levels**: trace, debug, info, warn, error, fatal
- **Call correlation**: every log entry includes `callId` for tracing a call across services
- **Privacy redaction**: PII fields masked via @korevg/extensions fast-redact

## Log Structure (Pino)

```json
{
  "level": 30,
  "time": 1703001234567,
  "callId": "abc123@192.168.1.1",
  "accountSid": "acc-xyz",
  "msg": "connecting to feature server",
  "req": { "method": "INVITE", "uri": "sip:+1234@carrier.com" }
}
```

## Observability Components
- **korevg-observability** — runtime instrumentation, wraps InfluxDB writes
- **korevg-time-series** — InfluxDB client for CDR and metric writes
- **stats-collector** — aggregates call stats (counts, durations, SIP status codes)
- **OpenTelemetry** — distributed tracing (Jaeger/Zipkin/OTLP export)

## Key Metrics (InfluxDB)
- Call counts (inbound/outbound, per account)
- Call duration
- SIP response codes (200, 404, 486, 503, etc.)
- Feature server response times
- Speech vendor latency (TTS/ASR)
- MySQL/Redis response times

## Debugging Patterns
- Filter by `callId` to trace a single call across all services
- `logger.error({err, callId}, 'message')` — always includes error object + callId
- `logger.info({callSid, accountSid}, 'call connected')` — business events
- `logger.debug({sdp}, 'SDP offer')` — detailed protocol logging (debug level only)
"""


def main():
    parser = argparse.ArgumentParser(description="Generate architecture documents")
    parser.add_argument("--dry-run", action="store_true", help="Preview without indexing")
    args = parser.parse_args()

    print("Scanning for architecture documentation...")
    all_docs = find_all_docs()
    print(f"  Found {len(all_docs)} markdown files")

    # Extract architecture-relevant sections from existing docs
    arch_sections = []
    for doc_path in all_docs:
        sections = extract_architecture_sections(doc_path)
        arch_sections.extend(sections)
    print(f"  Extracted {len(arch_sections)} architecture-relevant sections")

    # Build dependency graph
    dep_graph = build_dependency_graph()
    print(f"  Mapped dependencies for {len(dep_graph)} projects")

    # Generate synthetic architecture documents
    generated_docs = [
        ("system_overview", generate_system_overview(dep_graph, arch_sections)),
        ("sip_call_lifecycle", generate_sip_call_lifecycle()),
        ("media_architecture", generate_media_architecture()),
        ("logging_architecture", generate_logging_architecture()),
    ]

    # Combine: existing architecture sections + generated docs
    all_chunks = []

    # From existing docs — use hierarchical parent-child chunking
    from indexer.markdown_chunker import chunk_markdown_hierarchical

    # Group sections by source file to apply hierarchical chunking per-file
    docs_by_source = defaultdict(str)
    for section in arch_sections:
        docs_by_source[section["source"]] += f"\n## {section['section']}\n\n{section['content']}\n"

    for source_path, combined_content in docs_by_source.items():
        project = source_path.split(os.sep)[0] if os.sep in source_path else "root"
        doc_chunks = chunk_markdown_hierarchical(
            combined_content,
            source_file=source_path,
            project=project,
        )
        all_chunks.extend(doc_chunks)

    # From generated docs — use hierarchical parent-child chunking
    from indexer.markdown_chunker import chunk_markdown_hierarchical

    for doc_name, doc_content in generated_docs:
        doc_chunks = chunk_markdown_hierarchical(
            doc_content,
            source_file=f"generated/{doc_name}.md",
            project="korevg-platform",
        )
        all_chunks.extend(doc_chunks)

    print(f"\n  Total architecture chunks to index: {len(all_chunks)}")

    if args.dry_run:
        print("\n[DRY RUN] Would index these chunks:")
        for chunk in all_chunks[:20]:
            print(f"  • [{chunk['project']}] {chunk.get('section', '?')} ({len(chunk['content'])} chars)")
        if len(all_chunks) > 20:
            print(f"  ... and {len(all_chunks) - 20} more")
        return

    # Index into ChromaDB
    from indexer.store import VectorStore
    store = VectorStore()
    print("\nIndexing into 'architecture' collection...")
    stats = store.add_chunks(all_chunks, batch_size=20)
    print(f"  Done! {stats}")

    # Verify
    col = store.get_collection("architecture")
    print(f"  Architecture collection now has {col.count()} documents")


if __name__ == "__main__":
    main()
