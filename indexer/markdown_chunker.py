"""
Hierarchical Markdown Chunker — Parent-Child strategy.

Problem: Basic text splitting destroys header context, causing hallucinations.
Solution: Parse markdown structurally by headers, then create small child chunks
for precise vector matching, while storing the full parent section for LLM context.

Strategy:
1. Split markdown by header hierarchy (#, ##, ###)
2. Each header section becomes a "parent" chunk (full context)
3. Each parent is further split into small "child" chunks (~400 chars) for embedding
4. Child chunks get a context prefix (Header_1 > Header_2 > Header_3)
5. Child metadata includes `parent_content` — the full section to return to LLM

At retrieval time: vector search matches the small child chunk,
but we return the full parent_content to the LLM prompt.
"""
import re
import uuid


CHILD_CHUNK_SIZE = 400
CHILD_OVERLAP = 50


def chunk_markdown_hierarchical(content, source_file, project="korevg-platform"):
    """
    Split markdown into parent-child chunks with hierarchical context.

    Returns list of chunk dicts ready for VectorStore.add_chunks().
    Each child chunk has:
      - content: context_prefix + child_text (what gets embedded)
      - parent_content: full parent section text (what gets sent to LLM)
      - metadata: header hierarchy, source file, parent_id
    """
    sections = _split_by_headers(content)
    chunks = []

    for section in sections:
        parent_id = str(uuid.uuid4())
        parent_text = section["content"]
        header_path = section["header_path"]
        header_context = " > ".join(h for h in header_path if h)

        if len(parent_text.strip()) < 50:
            continue

        children = _split_into_children(parent_text)

        for child_text in children:
            context_prefix = f"Context: {header_context}\n" if header_context else ""
            enriched_content = context_prefix + child_text

            chunks.append({
                "type": "architecture",
                "content": enriched_content,
                "parent_content": parent_text,
                "filepath": source_file,
                "project": project,
                "rel_path": source_file,
                "section": section["header_path"][-1] or source_file,
                "parent_id": parent_id,
                "header_1": header_path[0] if len(header_path) > 0 else "",
                "header_2": header_path[1] if len(header_path) > 1 else "",
                "header_3": header_path[2] if len(header_path) > 2 else "",
            })

    return chunks


def _split_by_headers(content):
    """
    Parse markdown into sections preserving header hierarchy.
    Each section knows its full header path (H1 > H2 > H3).
    """
    lines = content.split("\n")
    sections = []
    current_h1 = ""
    current_h2 = ""
    current_h3 = ""
    current_body_lines = []
    current_level = 0

    def flush_section():
        body = "\n".join(current_body_lines).strip()
        if body:
            sections.append({
                "header_path": [current_h1, current_h2, current_h3],
                "content": body,
                "level": current_level,
            })

    for line in lines:
        h1_match = re.match(r"^#\s+(.+)", line)
        h2_match = re.match(r"^##\s+(.+)", line)
        h3_match = re.match(r"^###\s+(.+)", line)

        if h1_match:
            flush_section()
            current_h1 = h1_match.group(1).strip()
            current_h2 = ""
            current_h3 = ""
            current_body_lines = [line]
            current_level = 1
        elif h2_match:
            flush_section()
            current_h2 = h2_match.group(1).strip()
            current_h3 = ""
            current_body_lines = [line]
            current_level = 2
        elif h3_match:
            flush_section()
            current_h3 = h3_match.group(1).strip()
            current_body_lines = [line]
            current_level = 3
        else:
            current_body_lines.append(line)

    flush_section()
    return sections


def _split_into_children(text):
    """
    Split a parent section into smaller child chunks for embedding.
    Respects line boundaries — won't cut mid-line.
    Handles tables as atomic units.
    """
    if len(text) <= CHILD_CHUNK_SIZE:
        return [text]

    children = []
    lines = text.split("\n")
    current_chunk_lines = []
    current_len = 0
    in_table = False
    table_lines = []

    for line in lines:
        is_table_line = line.strip().startswith("|") or re.match(r"^\s*\|[-:| ]+\|\s*$", line)

        if is_table_line:
            if not in_table:
                in_table = True
                table_lines = []
            table_lines.append(line)
            continue
        elif in_table:
            # Table ended — treat entire table as atomic unit
            table_block = "\n".join(table_lines)
            if current_len + len(table_block) > CHILD_CHUNK_SIZE and current_chunk_lines:
                children.append("\n".join(current_chunk_lines))
                current_chunk_lines = []
                current_len = 0
            current_chunk_lines.append(table_block)
            current_len += len(table_block)
            in_table = False
            table_lines = []

        line_len = len(line) + 1  # +1 for newline
        if current_len + line_len > CHILD_CHUNK_SIZE and current_chunk_lines:
            children.append("\n".join(current_chunk_lines))
            # Overlap: keep last few lines for context continuity
            overlap_lines = current_chunk_lines[-2:] if len(current_chunk_lines) > 2 else []
            current_chunk_lines = overlap_lines[:]
            current_len = sum(len(l) + 1 for l in current_chunk_lines)

        current_chunk_lines.append(line)
        current_len += line_len

    # Flush remaining table if file ends with one
    if in_table and table_lines:
        table_block = "\n".join(table_lines)
        current_chunk_lines.append(table_block)

    if current_chunk_lines:
        children.append("\n".join(current_chunk_lines))

    return children
