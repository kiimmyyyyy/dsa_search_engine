#!/usr/bin/env python3
"""Entry point.

    python main.py                  launch the GUI on dataset/docs
    python main.py --docs DIR       use another folder of .txt files
    python main.py --cli            terminal mode (also used automatically if tkinter is missing)
    python main.py --query "text"   print results for one query and exit
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from src.engine import SearchEngine  # noqa: E402


def print_response(resp):
    if resp.suggestion:
        print(f"  Did you mean: {resp.suggestion} ?")
    if resp.unknown:
        print(f"  not found in any document: {', '.join(resp.unknown)}")
    if not resp.results:
        print("  no results")
    for i, r in enumerate(resp.results[:10], 1):
        print(f"  {i:>2}. {r.name:<34} score {r.score:.3f}  [{', '.join(r.matched)}]")
        print(f"      {r.snippet[:150]}")
    print(f"  ({resp.total} results, {resp.took_ms:.2f} ms)")


def cli(engine, query=None):
    print(f"{engine.num_docs} documents, {engine.vocab_size} unique words, indexed in {engine.build_ms:.0f} ms")
    if query is not None:
        print_response(engine.search(query))
        return
    print("Type a query (empty line to quit). Prefix with '?' to see autocomplete suggestions.")
    while True:
        try:
            q = input("search> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not q:
            return
        if q.startswith("?"):
            print("  ", engine.suggest(q[1:].lstrip()))
        else:
            print_response(engine.search(q))


def main():
    ap = argparse.ArgumentParser(description="Document search engine")
    ap.add_argument("--docs", default=os.path.join(HERE, "dataset", "docs"))
    ap.add_argument("--cli", action="store_true")
    ap.add_argument("--query")
    args = ap.parse_args()

    try:
        engine = SearchEngine(args.docs)
    except FileNotFoundError as exc:
        sys.exit(f"error: {exc}")
    if engine.num_docs == 0:
        sys.exit(f"error: no .txt files found in {args.docs}")

    if args.query is not None or args.cli:
        return cli(engine, args.query)
    try:
        from src import gui
    except ImportError:
        print("tkinter is not available in this Python install; falling back to terminal mode.")
        return cli(engine)
    gui.run(engine)


if __name__ == "__main__":
    main()
