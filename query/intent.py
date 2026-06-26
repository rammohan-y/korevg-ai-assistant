"""
Intent classifier — determines what kind of question the user is asking
and which collections/retrieval strategy to use.

This uses keyword heuristics (fast, no LLM call needed for routing).
"""
import re

INTENTS = {
    "architecture": {
        "keywords": [
            "architecture", "design", "how does", "how do", "flow",
            "component", "interact", "sequence", "diagram", "overview",
            "structure", "pattern", "relationship", "depends", "dependency",
            "microservice", "service", "module", "connect", "communicate",
            "lifecycle", "life cycle", "pipeline", "stages", "phases",
            "between", "end to end", "e2e", "system", "topology",
        ],
        "collections": ["architecture", "modules", "documentation"],
        "n_results": 8,
        "prompt_template": "architecture",
    },
    "debug_logs": {
        "keywords": [
            "log", "logger", "error", "warn", "debug", "trace",
            "pino", "stacktrace", "exception", "crash", "fail",
            "issue", "bug", "broken", "not working", "diagnose",
            "troubleshoot", "fix", "cause", "reason", "why does",
        ],
        "collections": ["logger_patterns", "functions", "configs"],
        "n_results": 10,
        "prompt_template": "debug",
    },
    "implement": {
        "keywords": [
            "implement", "add", "create", "build", "write",
            "new feature", "extend", "how to add", "code for",
            "generate", "scaffold", "template", "boilerplate",
        ],
        "collections": ["functions", "modules", "routes", "architecture"],
        "n_results": 8,
        "prompt_template": "implement",
    },
    "modify": {
        "keywords": [
            "modify", "change", "update", "refactor", "move",
            "rename", "replace", "remove", "delete", "edit",
            "where is", "find", "locate", "which file",
        ],
        "collections": ["functions", "modules", "configs"],
        "n_results": 8,
        "prompt_template": "modify",
    },
    "config": {
        "keywords": [
            "config", "environment", "env", "docker", "deploy",
            "nginx", "port", "setup", "install", "variable",
            "ecosystem", "pm2", "kubernetes", "k8s",
        ],
        "collections": ["configs", "documentation"],
        "n_results": 6,
        "prompt_template": "config",
    },
    "explain": {
        "keywords": [
            "explain", "what is", "what does", "describe", "tell me about",
            "understand", "mean", "purpose", "role",
        ],
        "collections": ["functions", "modules", "documentation", "architecture"],
        "n_results": 6,
        "prompt_template": "explain",
    },
}


def classify_intent(query):
    """Classify user query into an intent. Returns intent dict."""
    query_lower = query.lower()

    scores = {}
    for intent_name, intent_data in INTENTS.items():
        score = sum(1 for kw in intent_data["keywords"] if kw in query_lower)
        # Boost exact phrase matches
        score += sum(2 for kw in intent_data["keywords"] if re.search(r"\b" + re.escape(kw) + r"\b", query_lower))
        scores[intent_name] = score

    best = max(scores, key=scores.get)

    # Default to explain if no strong signal
    if scores[best] == 0:
        best = "explain"

    return {
        "intent": best,
        "collections": INTENTS[best]["collections"],
        "n_results": INTENTS[best]["n_results"],
        "prompt_template": INTENTS[best]["prompt_template"],
        "confidence": scores[best],
    }
