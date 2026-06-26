import os

SOURCES_ROOT = os.environ.get(
    "KOREVG_SOURCES", "/home/rammohanyadavalli/Downloads/savg/sources"
)
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
EMBED_MODEL = "nomic-embed-text"
LLM_MODEL = "deepseek-coder:6.7b-instruct"
CHROMA_PATH = os.path.join(os.path.dirname(__file__), "chroma_store")

# Projects to EXCLUDE from indexing.
# You can also list them in .excludes file (one per line).
EXCLUDE_PROJECTS = {
    "koreserver",
    "freeswitch",
    "korevg-llm-model",
    "rnnoise",
    "recordings",
    "gemini-s2s-example",
    "orpheus-tts",
    "orpheus-tts-gradio",
    "orpheus-tts-hf",
    "orpheus-tts-kaggle",
    "stats-collector",
    "savg-firewall",
    "freeswitch",
    "koreserver",
    "rnnoise",
}

# Load additional excludes from .excludes file if it exists
_excludes_file = os.path.join(os.path.dirname(__file__), ".excludes")
if os.path.exists(_excludes_file):
    with open(_excludes_file) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#"):
                EXCLUDE_PROJECTS.add(_line)

ALL_PROJECTS = [
    "jambonz-feature-server",
    "sbc-inbound",
    "sbc-outbound",
    "sbc-call-router",
    "sbc-sip-sidecar",
    "sbc-rtpengine-sidecar",
    "korevg-extensions",
    "korevg-db-helpers",
    "korevg-node",
    "korevg-observability",
    "korevg-speech-utils",
    "korevg-siprec-client-utils",
    "korevg-time-series",
    "korevg-verb-specifications",
    "korevg-client-apps",
    "korevg-video-recorder",
    "korevg-freeswitch-modules",
    "jambonz-api-server",
    "jambonz-webapp",
    "drachtio-server",
    "api-server",
    "webapp",
    "recording-sources"
]

# Final list after exclusions
PROJECTS = [p for p in ALL_PROJECTS if p not in EXCLUDE_PROJECTS]

SKIP_DIRS = {
    "node_modules", ".git", "dist", "build", "coverage",
    "vendor", ".nyc_output", "test_output", "__pycache__",
    "venv", ".venv", "chroma_db", "chroma_store",
}

CODE_EXTENSIONS = {
    ".js", ".ts", ".mjs", ".cjs",
    ".py",
    ".c", ".h",
    ".lua",
    ".json", ".yaml", ".yml",
    ".xml", ".conf",
    ".sh",
    ".sql",
    ".md",
}

MAX_FILE_SIZE = 100_000  # skip files larger than 100KB
