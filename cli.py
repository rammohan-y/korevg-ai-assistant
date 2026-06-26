#!/usr/bin/env python3
"""
KoreVG AI Assistant — CLI interface.

Usage:
    python cli.py                    # Interactive mode
    python cli.py ask "your question"  # Single question
    python cli.py index              # Re-index codebase
    python cli.py index --reset      # Clear and re-index
    python cli.py stats              # Show index stats
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(__file__))

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from config import LLM_MODEL, SOURCES_ROOT
from orchestrator.supervisor import Supervisor


console = Console()


def cmd_ask(query, verbose=False, stream=True):
    """Ask a single question."""
    supervisor = Supervisor()

    if stream:
        console.print(f"\n[dim]Intent classifying...[/dim]")
        result_gen = supervisor.ask(query, stream=True, verbose=verbose)

        full_text = []
        metadata = None
        console.print()
        for token in result_gen:
            if token is None:
                # Next yield is metadata
                metadata = next(result_gen)
                break
            full_text.append(token)
            print(token, end="", flush=True)
        print()

        if metadata:
            _print_sources(metadata.get("sources", []))
    else:
        result = supervisor.ask(query, stream=False, verbose=verbose)
        console.print()
        console.print(Markdown(result["answer"]))
        console.print()
        _print_sources(result.get("sources", []))
        if verbose and "timing" in result:
            t = result["timing"]
            console.print(f"[dim]Retrieval: {t['retrieval']:.2f}s | LLM: {t['llm']:.1f}s[/dim]")


def cmd_logs(log_text, level=None, verbose=False):
    """Analyze log output."""
    supervisor = Supervisor()
    result = supervisor.ask_about_logs(log_text, level=level, verbose=verbose)
    console.print()
    console.print(Markdown(result["answer"]))
    console.print()
    _print_sources(result.get("sources", []))


def cmd_index(reset=False):
    """Run the indexer."""
    from index_codebase import main as index_main
    sys.argv = ["index_codebase.py"]
    if reset:
        sys.argv.append("--reset")
    index_main()


def cmd_stats():
    """Show index statistics."""
    from indexer.store import VectorStore, COLLECTIONS
    store = VectorStore()
    table = Table(title="Index Statistics")
    table.add_column("Collection", style="cyan")
    table.add_column("Documents", style="green", justify="right")
    table.add_column("Description", style="dim")

    total = 0
    for name, desc in COLLECTIONS.items():
        try:
            col = store.get_collection(name)
            count = col.count()
            total += count
            table.add_row(name, str(count), desc)
        except Exception:
            table.add_row(name, "0", desc)

    table.add_row("TOTAL", str(total), "", style="bold")
    console.print(table)


def cmd_interactive():
    """Interactive REPL mode."""
    console.print(Panel.fit(
        "[bold cyan]KoreVG AI Assistant[/bold cyan]\n"
        f"Model: {LLM_MODEL} | Sources: {SOURCES_ROOT}\n\n"
        "Commands:\n"
        "  [green]/index[/green]     — Re-index codebase\n"
        "  [green]/stats[/green]     — Show index stats\n"
        "  [green]/verbose[/green]   — Toggle verbose mode\n"
        "  [green]/logs[/green] TEXT — Analyze log output\n"
        "  [green]/quit[/green]      — Exit\n"
        "  Or just type your question.",
        title="Welcome",
    ))

    verbose = False

    while True:
        try:
            query = console.input("\n[bold green]>>> [/bold green]").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nBye!")
            break

        if not query:
            continue
        if query in ("/quit", "/exit", "/q"):
            break
        if query == "/index":
            cmd_index()
            continue
        if query == "/stats":
            cmd_stats()
            continue
        if query == "/verbose":
            verbose = not verbose
            console.print(f"Verbose: {'on' if verbose else 'off'}")
            continue
        if query.startswith("/logs "):
            cmd_logs(query[6:], verbose=verbose)
            continue

        cmd_ask(query, verbose=verbose, stream=True)


def _print_sources(sources):
    """Print source references."""
    if not sources:
        return
    seen = set()
    unique = []
    for s in sources:
        f = s.get("file", "")
        if f and f not in seen:
            seen.add(f)
            unique.append(s)

    if unique:
        console.print("[dim]Sources:[/dim]")
        for s in unique[:8]:
            dist = f" (dist={s['distance']:.3f})" if "distance" in s else ""
            console.print(f"  [dim]• {s['file']} [{s['collection']}]{dist}[/dim]")


def main():
    parser = argparse.ArgumentParser(description="KoreVG AI Assistant")
    sub = parser.add_subparsers(dest="command")

    ask_p = sub.add_parser("ask", help="Ask a question")
    ask_p.add_argument("query", nargs="+")
    ask_p.add_argument("-v", "--verbose", action="store_true")
    ask_p.add_argument("--no-stream", action="store_true")

    idx_p = sub.add_parser("index", help="Index the codebase")
    idx_p.add_argument("--reset", action="store_true")

    sub.add_parser("stats", help="Show index stats")

    logs_p = sub.add_parser("logs", help="Analyze log output")
    logs_p.add_argument("text", nargs="+")
    logs_p.add_argument("--level", choices=["info", "warn", "error", "debug", "fatal"])

    args = parser.parse_args()

    if args.command == "ask":
        cmd_ask(" ".join(args.query), verbose=args.verbose, stream=not args.no_stream)
    elif args.command == "index":
        cmd_index(reset=args.reset)
    elif args.command == "stats":
        cmd_stats()
    elif args.command == "logs":
        cmd_logs(" ".join(args.text), level=args.level)
    else:
        cmd_interactive()


if __name__ == "__main__":
    main()
