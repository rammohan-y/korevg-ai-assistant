#!/usr/bin/env python3
"""
Unit test RAG retrieval quality — NO LLM calls.
Tests: intent classification, vector search, collection routing, result relevance.

Usage:
    python test_rag.py            # Run all tests
    python test_rag.py -v         # Verbose — show retrieved docs
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(__file__))

from query.intent import classify_intent
from query.retriever import Retriever
from indexer.store import VectorStore

VERBOSE = False


def test_intent_classification():
    """Test that queries get routed to the right intent."""
    print("\n═══ Intent Classification ═══")
    cases = [
        ("what is life cycle of SIP call", "architecture"),
        ("how does sbc-inbound route calls", "architecture"),
        ("why am I seeing 'endpoint creation failed' in logs", "debug_logs"),
        ("logger.error callId feature server connection failed", "debug_logs"),
        ("how to add a new verb to feature server", "implement"),
        ("implement a custom middleware for sbc-outbound", "implement"),
        ("modify the call routing logic to support weighted routing", "modify"),
        ("where is the DTMF handling code", "modify"),
        ("what environment variables control recording", "config"),
        ("docker compose setup for development", "config"),
        ("explain what drachtio-srf does", "explain"),
        ("what is rtpengine used for", "explain"),
    ]

    passed = 0
    for query, expected_intent in cases:
        result = classify_intent(query)
        actual = result["intent"]
        ok = "✅" if actual == expected_intent else "❌"
        if actual == expected_intent:
            passed += 1
        print(f"  {ok} \"{query[:50]}\" → {actual} (expected: {expected_intent})")

    print(f"\n  Result: {passed}/{len(cases)} passed")
    return passed == len(cases)


def test_retrieval_relevance():
    """Test that vector search returns relevant documents."""
    print("\n═══ Retrieval Relevance ═══")
    retriever = Retriever()

    cases = [
        {
            "query": "SIP call lifecycle inbound INVITE",
            "intent": {"collections": ["architecture", "modules", "documentation"], "n_results": 5, "prompt_template": "architecture"},
            "expect_in_results": ["sbc-inbound", "INVITE"],
        },
        {
            "query": "logger.error endpoint creation failed",
            "intent": {"collections": ["logger_patterns", "functions", "configs"], "n_results": 5, "prompt_template": "debug"},
            "expect_in_results": ["logger", "error"],
        },
        {
            "query": "how to add a new verb",
            "intent": {"collections": ["functions", "modules", "routes", "architecture"], "n_results": 5, "prompt_template": "implement"},
            "expect_in_results": ["verb", "feature-server"],
        },
        {
            "query": "FreeSWITCH failover disconnect",
            "intent": {"collections": ["architecture", "modules", "documentation"], "n_results": 5, "prompt_template": "architecture"},
            "expect_in_results": ["failover"],
        },
        {
            "query": "rtpengine media codec transcoding",
            "intent": {"collections": ["architecture", "modules", "documentation"], "n_results": 5, "prompt_template": "architecture"},
            "expect_in_results": ["rtpengine"],
        },
        {
            "query": "JAMBONES_REDIS_HOST environment variable",
            "intent": {"collections": ["configs", "documentation"], "n_results": 5, "prompt_template": "config"},
            "expect_in_results": ["REDIS"],
        },
    ]

    passed = 0
    for case in cases:
        results = retriever.retrieve(case["query"], case["intent"])
        # Check if any expected terms appear in results
        all_text = " ".join([r["document"] for r in results]).lower()
        found = [term for term in case["expect_in_results"] if term.lower() in all_text]
        missing = [term for term in case["expect_in_results"] if term.lower() not in all_text]

        ok = "✅" if not missing else "❌"
        if not missing:
            passed += 1
        print(f"  {ok} \"{case['query'][:45]}\"")
        print(f"      Found: {found}, Missing: {missing}, Results: {len(results)}")

        if VERBOSE and results:
            print(f"      Top 3 hits:")
            for r in results[:3]:
                meta = r["metadata"]
                print(f"        - [{r['collection']}] {meta.get('rel_path', '?')[:40]} (dist={r['distance']:.3f})")

    print(f"\n  Result: {passed}/{len(cases)} passed")
    return passed == len(cases)


def test_collection_routing():
    """Test that different queries hit different collections."""
    print("\n═══ Collection Routing ═══")
    retriever = Retriever()

    cases = [
        {
            "query": "logger.warn session timeout sending BYE",
            "expected_collection": "logger_patterns",
            "intent": {"collections": ["logger_patterns", "functions", "configs"], "n_results": 5, "prompt_template": "debug"},
        },
        {
            "query": "SIP call flow between sbc-inbound and feature-server",
            "expected_collection": "architecture",
            "intent": {"collections": ["architecture", "modules", "documentation"], "n_results": 5, "prompt_template": "architecture"},
        },
        {
            "query": "express router POST /Accounts",
            "expected_collection": "routes",
            "intent": {"collections": ["functions", "modules", "routes", "architecture"], "n_results": 5, "prompt_template": "implement"},
        },
    ]

    passed = 0
    for case in cases:
        results = retriever.retrieve(case["query"], case["intent"])
        if results:
            top_collection = results[0]["collection"]
            ok = "✅" if top_collection == case["expected_collection"] else "⚠️"
            if top_collection == case["expected_collection"]:
                passed += 1
            print(f"  {ok} \"{case['query'][:45]}\"")
            print(f"      Top hit from: {top_collection} (expected: {case['expected_collection']})")
        else:
            print(f"  ❌ \"{case['query'][:45]}\" — no results!")

    print(f"\n  Result: {passed}/{len(cases)} passed")
    return passed == len(cases)


def test_project_filter():
    """Test retrieval scoped to a specific project."""
    print("\n═══ Project-Scoped Retrieval ═══")
    retriever = Retriever()

    results = retriever.retrieve_by_project("call session", "sbc-inbound", n_results=5)
    all_projects = set(r["metadata"].get("project", "") for r in results)

    ok = "✅" if all_projects == {"sbc-inbound"} else "❌"
    print(f"  {ok} Project filter: queried sbc-inbound, got results from: {all_projects}")

    if VERBOSE and results:
        for r in results[:3]:
            print(f"      - {r['metadata'].get('rel_path', '?')[:50]}")

    return all_projects == {"sbc-inbound"}


def test_log_retrieval():
    """Test specialized log pattern retrieval."""
    print("\n═══ Log Pattern Retrieval ═══")
    retriever = Retriever()

    # Search for error-level logs
    results = retriever.retrieve_logs("connection failed", level="error")
    has_results = len(results) > 0
    has_error_level = any(r["metadata"].get("level") == "error" for r in results)

    ok = "✅" if has_results else "❌"
    print(f"  {ok} Log search 'connection failed': {len(results)} results")

    ok2 = "✅" if has_error_level else "⚠️"
    print(f"  {ok2} Contains error-level logs: {has_error_level}")

    if VERBOSE and results:
        for r in results[:3]:
            meta = r["metadata"]
            print(f"      - [{meta.get('level')}] {meta.get('rel_path', '?')[:40]} line {meta.get('line_number', '?')}")

    return has_results


def test_code_snippet_quality():
    """Test that retrieved code snippets are actual usable code, not just metadata."""
    print("\n═══ Code Snippet Quality ═══")
    retriever = Retriever()

    cases = [
        {
            "query": "function that handles incoming SIP INVITE",
            "intent": {"collections": ["functions", "modules"], "n_results": 5, "prompt_template": "explain"},
            "expect_code_patterns": ["function", "("],  # any function signature
        },
        {
            "query": "middleware for call limit enforcement",
            "intent": {"collections": ["functions", "modules", "routes"], "n_results": 5, "prompt_template": "implement"},
            "expect_code_patterns": ["limit", "{"],  # code with limit logic
        },
        {
            "query": "redis connection setup",
            "intent": {"collections": ["functions", "configs", "modules"], "n_results": 5, "prompt_template": "explain"},
            "expect_code_patterns": ["redis"],
        },
        {
            "query": "rtpengine offer SDP",
            "intent": {"collections": ["functions", "modules", "architecture"], "n_results": 5, "prompt_template": "explain"},
            "expect_code_patterns": ["rtpengine"],
        },
    ]

    passed = 0
    for case in cases:
        results = retriever.retrieve(case["query"], case["intent"])
        if not results:
            print(f"  ❌ \"{case['query'][:45]}\" — no results")
            continue

        # Check top result contains actual code patterns
        top_doc = results[0]["document"].lower()
        found = [p for p in case["expect_code_patterns"] if p.lower() in top_doc]
        missing = [p for p in case["expect_code_patterns"] if p.lower() not in top_doc]

        # Check it's not just a one-liner — should have multiple lines (actual code body)
        line_count = results[0]["document"].count("\n")
        has_substance = line_count >= 3

        # Check it has a file path reference
        has_filepath = bool(results[0]["metadata"].get("rel_path"))

        all_good = not missing and has_substance and has_filepath
        ok = "✅" if all_good else "❌"
        if all_good:
            passed += 1

        print(f"  {ok} \"{case['query'][:45]}\"")
        print(f"      Patterns found: {found}, missing: {missing}")
        print(f"      Lines: {line_count}, has filepath: {has_filepath}")

        if VERBOSE and results:
            print(f"      Top hit: {results[0]['metadata'].get('rel_path', '?')}")
            # Show first 3 lines of the snippet
            snippet_lines = results[0]["document"].split("\n")[:5]
            for line in snippet_lines:
                print(f"        | {line[:80]}")

    print(f"\n  Result: {passed}/{len(cases)} passed")
    return passed == len(cases)


def test_function_retrieval_has_body():
    """Test that function chunks contain actual function bodies, not just names."""
    print("\n═══ Function Body Completeness ═══")
    store = VectorStore()
    collection = store.get_collection("functions")

    # Query for function patterns known to exist in the index
    cases = [
        "initLocals",
        "getAccountDetails",
        "normalizeNumbers",
        "invokeWebCallback",
    ]

    passed = 0
    for func_name in cases:
        results = collection.query(query_texts=[func_name], n_results=3)
        if not results["documents"] or not results["documents"][0]:
            print(f"  ⚠️  \"{func_name}\" — no results")
            continue

        top_doc = results["documents"][0][0]

        # A good function chunk should have:
        has_braces = "{" in top_doc and "}" in top_doc  # actual code block
        has_func_indicator = any(kw in top_doc for kw in ["function", "=>", "async", "const", "(", ")"]) # func signature
        has_file_ref = "File:" in top_doc  # our chunk format includes file path
        min_length = len(top_doc) > 100  # not just a stub

        all_good = has_braces and has_func_indicator and min_length and has_file_ref
        ok = "✅" if all_good else "❌"
        if all_good:
            passed += 1

        print(f"  {ok} \"{func_name}\" — braces:{has_braces}, func:{has_func_indicator}, file_ref:{has_file_ref}, len:{len(top_doc)}")

        if VERBOSE:
            lines = top_doc.split("\n")[:4]
            for line in lines:
                print(f"        | {line[:80]}")

    print(f"\n  Result: {passed}/{len(cases)} passed")
    return passed >= 2  # at least half should match (not all func names may exist)


def main():
    global VERBOSE
    parser = argparse.ArgumentParser(description="Test RAG retrieval (no LLM)")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show retrieved documents")
    args = parser.parse_args()
    VERBOSE = args.verbose

    print("╔══════════════════════════════════════╗")
    print("║   RAG Unit Test (no LLM calls)       ║")
    print("╚══════════════════════════════════════╝")

    results = []
    results.append(("Intent Classification", test_intent_classification()))
    results.append(("Retrieval Relevance", test_retrieval_relevance()))
    results.append(("Collection Routing", test_collection_routing()))
    results.append(("Project Filter", test_project_filter()))
    results.append(("Log Retrieval", test_log_retrieval()))
    results.append(("Code Snippet Quality", test_code_snippet_quality()))
    results.append(("Function Body Completeness", test_function_retrieval_has_body()))

    print("\n═══ Summary ═══")
    all_passed = True
    for name, passed in results:
        ok = "✅" if passed else "❌"
        if not passed:
            all_passed = False
        print(f"  {ok} {name}")

    print(f"\n  {'All tests passed!' if all_passed else 'Some tests failed.'}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
