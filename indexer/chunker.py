"""
Intelligent chunker — extracts semantically meaningful chunks from source files.

Problems with the old approach:
- Only extracted raw function bodies without context
- No awareness of what the function does or how it connects to others
- No module-level summaries
- Configs/package.json were ignored
- Logger patterns not extracted

This chunker produces multiple chunk TYPES per file:
1. module_summary — imports, exports, purpose (from file header/package.json)
2. function — individual function with its JSDoc/comments, params, and 3-line context
3. class — class definition with method signatures
4. config — environment vars, docker configs, ecosystem configs
5. logger_pattern — every logger.info/warn/error call with surrounding context
6. route — Express/HTTP route definitions
7. dependency — require/import statements showing inter-project wiring
"""
import re
import os
import json


def chunk_file(content, filepath, project, rel_path):
    """Return a list of chunk dicts from a file."""
    ext = os.path.splitext(filepath)[1].lower()
    chunks = []

    if ext in (".js", ".mjs", ".cjs", ".ts"):
        chunks.extend(_chunk_javascript(content, filepath, project, rel_path))
    elif ext == ".py":
        chunks.extend(_chunk_python(content, filepath, project, rel_path))
    elif ext in (".json",):
        chunks.extend(_chunk_json(content, filepath, project, rel_path))
    elif ext in (".yaml", ".yml"):
        chunks.extend(_chunk_config(content, filepath, project, rel_path, "yaml"))
    elif ext in (".xml", ".conf"):
        chunks.extend(_chunk_config(content, filepath, project, rel_path, "xml"))
    elif ext == ".md":
        chunks.extend(_chunk_markdown(content, filepath, project, rel_path))
    elif ext in (".sh",):
        chunks.extend(_chunk_config(content, filepath, project, rel_path, "shell"))
    elif ext in (".c", ".h"):
        chunks.extend(_chunk_c(content, filepath, project, rel_path))
    elif ext == ".sql":
        chunks.extend(_chunk_config(content, filepath, project, rel_path, "sql"))

    return chunks


def _make_chunk(chunk_type, content, filepath, project, rel_path, **extra):
    """Create a standardized chunk dict."""
    return {
        "type": chunk_type,
        "content": content,
        "filepath": filepath,
        "project": project,
        "rel_path": rel_path,
        **extra,
    }


def _chunk_javascript(content, filepath, project, rel_path):
    chunks = []
    lines = content.split("\n")
    filename = os.path.basename(filepath)

    # 1. Module summary — first 50 lines (imports, initial setup)
    header_lines = lines[:50]
    imports = [l for l in header_lines if re.match(r"^\s*(const|let|var)\s+\w+\s*=\s*require\(", l) or re.match(r"^\s*import\s+", l)]
    exports = [l for l in lines if re.match(r"^\s*(module\.exports|exports\.|export\s+(default|const|function|class))", l)]

    if imports or exports:
        summary = f"File: {rel_path}\nProject: {project}\n"
        if imports:
            summary += "Imports:\n" + "\n".join(imports[:20]) + "\n"
        if exports:
            summary += "Exports:\n" + "\n".join(exports[:10]) + "\n"
        chunks.append(_make_chunk("module_summary", summary, filepath, project, rel_path))

    # 2. Functions — regex-based extraction with preceding comments
    func_patterns = [
        # async function name(...)
        r"^(\s*(?:async\s+)?function\s+(\w+)\s*\([^)]*\))",
        # const name = async (...) => {
        r"^(\s*(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?\([^)]*\)\s*=>)",
        # const name = function(...)
        r"^(\s*(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?function\s*\([^)]*\))",
        # method(params) { — class methods
        r"^(\s+(?:async\s+)?(\w+)\s*\([^)]*\)\s*\{)",
    ]

    CONTROL_FLOW = {"if", "else", "for", "while", "switch", "catch", "do", "try", "finally", "return", "throw"}

    i = 0
    while i < len(lines):
        for pattern in func_patterns:
            m = re.match(pattern, lines[i])
            if m:
                func_name = m.group(2)
                if func_name in CONTROL_FLOW:
                    break
                # Grab preceding comment block (up to 10 lines)
                comment_start = i
                for j in range(max(0, i - 10), i):
                    if re.match(r"^\s*(//|/\*|\*)", lines[j]):
                        comment_start = j
                        break

                # Find function end (brace counting)
                func_end = _find_block_end(lines, i)
                func_body = "\n".join(lines[comment_start:func_end + 1])

                if len(func_body.strip()) > 20 and func_end - comment_start < 200:
                    chunks.append(_make_chunk(
                        "function",
                        f"File: {rel_path}\nFunction: {func_name}\n\n{func_body}",
                        filepath, project, rel_path,
                        name=func_name, start_line=comment_start + 1, end_line=func_end + 1,
                    ))
                i = func_end
                break
        i += 1

    # 3. Logger patterns
    logger_chunks = _extract_logger_patterns(lines, filepath, project, rel_path)
    chunks.extend(logger_chunks)

    # 4. Route definitions
    route_chunks = _extract_routes(lines, filepath, project, rel_path)
    chunks.extend(route_chunks)

    # 5. Environment variable usage
    env_refs = [l.strip() for l in lines if "process.env." in l]
    if env_refs:
        env_content = f"File: {rel_path}\nEnvironment variables used:\n" + "\n".join(env_refs[:30])
        chunks.append(_make_chunk("config", env_content, filepath, project, rel_path, subtype="env_vars"))

    return chunks


def _chunk_python(content, filepath, project, rel_path):
    chunks = []
    lines = content.split("\n")

    # Functions and classes via regex
    i = 0
    while i < len(lines):
        # def function or class
        m = re.match(r"^(class|def)\s+(\w+)", lines[i])
        if m:
            kind = m.group(1)
            name = m.group(2)
            indent = len(lines[i]) - len(lines[i].lstrip())
            # Find end by indentation
            end = i + 1
            while end < len(lines) and (not lines[end].strip() or (len(lines[end]) - len(lines[end].lstrip())) > indent):
                end += 1
            body = "\n".join(lines[max(0, i - 3):end])
            if len(body.strip()) > 20:
                chunk_type = "class" if kind == "class" else "function"
                chunks.append(_make_chunk(
                    chunk_type,
                    f"File: {rel_path}\n{kind.title()}: {name}\n\n{body}",
                    filepath, project, rel_path,
                    name=name, start_line=i + 1, end_line=end,
                ))
            i = end
        else:
            i += 1

    return chunks


def _chunk_json(content, filepath, project, rel_path):
    chunks = []
    filename = os.path.basename(filepath)

    if filename == "package.json":
        try:
            pkg = json.loads(content)
            summary_parts = [f"File: {rel_path}", f"Package: {pkg.get('name', 'unknown')}"]
            if pkg.get("description"):
                summary_parts.append(f"Description: {pkg['description']}")
            if pkg.get("scripts"):
                summary_parts.append("Scripts: " + ", ".join(pkg["scripts"].keys()))
            if pkg.get("dependencies"):
                summary_parts.append("Dependencies: " + ", ".join(sorted(pkg["dependencies"].keys())))
            chunks.append(_make_chunk("config", "\n".join(summary_parts), filepath, project, rel_path, subtype="package_json"))
        except json.JSONDecodeError:
            pass
    elif filename in ("ecosystem.config.js", ".env.example", "docker-compose.yaml", "docker-compose.yml"):
        chunks.append(_make_chunk("config", f"File: {rel_path}\n\n{content[:3000]}", filepath, project, rel_path, subtype=filename))
    else:
        # Other JSON configs — index if small enough
        if len(content) < 5000:
            chunks.append(_make_chunk("config", f"File: {rel_path}\n\n{content}", filepath, project, rel_path, subtype="json"))

    return chunks


def _chunk_config(content, filepath, project, rel_path, lang):
    if len(content) > 10000:
        content = content[:10000] + "\n... (truncated)"
    return [_make_chunk("config", f"File: {rel_path}\nType: {lang}\n\n{content}", filepath, project, rel_path, subtype=lang)]


def _chunk_markdown(content, filepath, project, rel_path):
    chunks = []
    # Split by headers
    sections = re.split(r"^(#{1,3}\s+.+)$", content, flags=re.MULTILINE)
    current_header = "Introduction"
    current_body = ""

    for part in sections:
        if re.match(r"^#{1,3}\s+", part):
            if current_body.strip():
                doc = f"File: {rel_path}\nSection: {current_header}\n\n{current_body.strip()}"
                if len(doc) > 50:
                    chunks.append(_make_chunk("documentation", doc, filepath, project, rel_path, section=current_header))
            current_header = part.strip("# \n")
            current_body = ""
        else:
            current_body += part

    if current_body.strip():
        doc = f"File: {rel_path}\nSection: {current_header}\n\n{current_body.strip()}"
        if len(doc) > 50:
            chunks.append(_make_chunk("documentation", doc, filepath, project, rel_path, section=current_header))

    return chunks


def _chunk_c(content, filepath, project, rel_path):
    chunks = []
    lines = content.split("\n")

    # Extract C functions
    i = 0
    while i < len(lines):
        # Match function definitions: return_type function_name(params) {
        m = re.match(r"^(\w[\w\s\*]+?)\s+(\w+)\s*\([^;]*\)\s*\{?\s*$", lines[i])
        if m and not re.match(r"^\s*(if|else|while|for|switch|return|typedef|struct|enum)", lines[i]):
            func_name = m.group(2)
            func_end = _find_block_end(lines, i)
            body = "\n".join(lines[max(0, i - 2):func_end + 1])
            if 20 < len(body) < 8000:
                chunks.append(_make_chunk(
                    "function",
                    f"File: {rel_path}\nFunction: {func_name}\n\n{body}",
                    filepath, project, rel_path,
                    name=func_name, start_line=i + 1, end_line=func_end + 1,
                ))
            i = func_end
        i += 1

    return chunks


def _extract_logger_patterns(lines, filepath, project, rel_path):
    """Extract all logger calls with 3 lines of surrounding context."""
    chunks = []
    logger_re = re.compile(r"\b(logger|log)\.(info|warn|error|debug|fatal|trace)\s*\(")

    for i, line in enumerate(lines):
        if logger_re.search(line):
            start = max(0, i - 3)
            end = min(len(lines), i + 4)
            snippet = "\n".join(lines[start:end])
            level = logger_re.search(line).group(2)
            chunks.append(_make_chunk(
                "logger_pattern",
                f"File: {rel_path}\nLog level: {level}\nLine: {i + 1}\n\n{snippet}",
                filepath, project, rel_path,
                level=level, line_number=i + 1,
            ))

    return chunks


def _extract_routes(lines, filepath, project, rel_path):
    """Extract Express route definitions."""
    chunks = []
    route_re = re.compile(r"\.(get|post|put|delete|patch|use|all)\s*\(\s*['\"/]")

    for i, line in enumerate(lines):
        if route_re.search(line):
            start = max(0, i - 1)
            end = min(len(lines), i + 10)
            snippet = "\n".join(lines[start:end])
            method = route_re.search(line).group(1).upper()
            chunks.append(_make_chunk(
                "route",
                f"File: {rel_path}\nHTTP method: {method}\n\n{snippet}",
                filepath, project, rel_path,
                method=method, line_number=i + 1,
            ))

    return chunks


def _find_block_end(lines, start_line):
    """Find matching closing brace for a block starting at start_line."""
    depth = 0
    for i in range(start_line, min(len(lines), start_line + 300)):
        depth += lines[i].count("{") - lines[i].count("}")
        if depth <= 0 and i > start_line:
            return i
    return min(start_line + 50, len(lines) - 1)
