"""
Source code scanner — walks the workspace and yields files with metadata.
"""
import os
from config import SOURCES_ROOT, PROJECTS, SKIP_DIRS, CODE_EXTENSIONS, MAX_FILE_SIZE


def iter_source_files():
    """Yield (filepath, project_name, relative_path) for all indexable files."""
    for project in PROJECTS:
        project_path = os.path.join(SOURCES_ROOT, project)
        if not os.path.isdir(project_path):
            continue
        for root, dirs, files in os.walk(project_path):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for fname in files:
                ext = os.path.splitext(fname)[1].lower()
                if ext not in CODE_EXTENSIONS:
                    continue
                full_path = os.path.join(root, fname)
                if os.path.getsize(full_path) > MAX_FILE_SIZE:
                    continue
                rel_path = os.path.relpath(full_path, SOURCES_ROOT)
                yield full_path, project, rel_path


def read_file(filepath):
    """Read file content, return None if unreadable."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except (OSError, IOError):
        return None
