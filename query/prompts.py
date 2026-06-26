"""
Prompt templates for different intent types.
These format the retrieved context + user query into effective LLM prompts.
"""

SYSTEM_PROMPT = """You are an expert on the KoreVG voice gateway platform — a SIP/VoIP system built on:
- Node.js microservices (jambonz-feature-server, sbc-inbound, sbc-outbound, sbc-call-router)
- FreeSWITCH for media handling (TTS, STT, audio playback — controlled by feature-server)
- Drachtio for SIP signaling
- rtpengine for RTP media proxying (kernel-space, controlled by SBC layer)
- MySQL for configuration, InfluxDB for metrics
- Pino structured logging throughout

IMPORTANT RULES:
1. Answer ONLY based on the provided context. Do NOT invent information.
2. If you are unsure about something, say "I'm not certain" rather than guessing.
3. Be specific — reference file paths, function names, and line numbers.
4. Pay attention to the "Context:" prefix on each section — it tells you the header hierarchy."""


TEMPLATES = {
    "architecture": """Based on the following code from the KoreVG voice gateway codebase, explain the architecture and design.

## Retrieved Code Context
{context}

## Question
{query}

## Instructions
- Describe the components involved and how they interact
- Show the data/call flow between services
- Reference specific files and functions
- If appropriate, describe the flow as a sequence (step 1, 2, 3...)
- Use Mermaid diagram syntax if a visual would help""",

    "debug": """Based on the following code and logger patterns from the KoreVG codebase, help diagnose the issue.

## Retrieved Code Context
{context}

## Question
{query}

## Instructions
- Identify what the log messages mean in context
- Trace the code path that would produce these logs
- Suggest likely root causes
- Recommend specific fixes with file paths and line numbers
- If relevant, suggest what additional logs to check""",

    "implement": """Based on the following existing code patterns from the KoreVG codebase, guide the implementation.

## Retrieved Code Context
{context}

## Question
{query}

## Instructions
- Show how similar features are implemented in the existing code
- Provide a step-by-step implementation plan
- Generate code that follows the existing patterns and conventions
- Specify which files to create/modify
- Include any necessary configuration changes""",

    "modify": """Based on the following code from the KoreVG codebase, help modify the existing functionality.

## Retrieved Code Context
{context}

## Question
{query}

## Instructions
- Identify the exact files and functions to modify
- Show the current implementation
- Provide the modified code
- Explain what changes are needed and why
- Warn about any side effects or dependencies that might break""",

    "config": """Based on the following configuration from the KoreVG voice gateway, answer the question.

## Retrieved Code Context
{context}

## Question
{query}

## Instructions
- Reference specific config files and their locations
- Explain what each setting does
- Show correct values and formats
- Warn about common misconfigurations""",

    "explain": """Based on the following code from the KoreVG voice gateway codebase, explain the concept.

## Retrieved Code Context
{context}

## Question
{query}

## Instructions
- Explain clearly what the code does and why
- Reference the specific files and functions
- Describe how it fits into the larger system
- Use examples if helpful""",
}


MAX_CONTEXT_CHARS = 6000  # ~2200 tokens — parent-child gives richer context


def build_prompt(query, intent_info, retrieved_docs):
    """Build the full prompt from template + retrieved context.

    Uses parent_content (full section) when available for richer LLM context,
    falling back to the child chunk (embedded document) otherwise.
    """
    template_key = intent_info["prompt_template"]
    template = TEMPLATES.get(template_key, TEMPLATES["explain"])

    # Format retrieved documents into context block, respecting token budget
    # Deduplicate by parent_id — multiple child chunks from same section should appear once
    seen_parents = set()
    context_parts = []
    total_chars = 0

    for i, doc in enumerate(retrieved_docs, 1):
        meta = doc["metadata"]
        parent_id = meta.get("parent_id", "")

        # Skip if we already included this parent section
        if parent_id and parent_id in seen_parents:
            continue
        if parent_id:
            seen_parents.add(parent_id)

        header = f"### [{i}] {meta.get('rel_path', 'unknown')} ({meta.get('type', '')})"
        if meta.get("name"):
            header += f" — {meta['name']}"
        if meta.get("header_1"):
            header += f" | {meta['header_1']}"
            if meta.get("header_2"):
                header += f" > {meta['header_2']}"

        # Use parent_content (full section) if available, otherwise fall back to child chunk
        doc_text = doc.get("parent_content") or meta.get("parent_content") or doc["document"]
        doc_text = doc_text[:3000]  # cap individual sections

        part = f"{header}\n```\n{doc_text}\n```"

        if total_chars + len(part) > MAX_CONTEXT_CHARS:
            break
        context_parts.append(part)
        total_chars += len(part)

    context = "\n\n".join(context_parts)

    user_prompt = template.format(context=context, query=query)
    return SYSTEM_PROMPT, user_prompt
