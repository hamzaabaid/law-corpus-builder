#!/usr/bin/env python3
"""Search a local law corpus (SQLite FTS5 index) built with law-corpus-builder.

Usage:
  python3 search.py "section 36"              # AND of terms, ranked by bm25
  python3 search.py "unpaid wages overtime" --limit 5
  python3 search.py --phrase "reasonable notice" --limit 3
  python3 search.py --source my-act-2000 "cancellation"

Output: for each hit, the source title, section heading, FTS5 snippet
with matched terms marked, and the chunk id (rowid) so the full chunk
can be retrieved. Always cite the source title + section when quoting.
"""
import argparse
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "index.db"


def fts_query(query: str, phrase: bool) -> str:
    """Turn a user query into a safe FTS5 MATCH expression."""
    query = query.strip()
    if phrase:
        safe = query.replace('"', '""')
        return f'"{safe}"'
    # split on whitespace; quote each token; AND them together
    tokens = [t for t in query.replace('"', "").split() if t]
    if not tokens:
        return ""
    parts = []
    for t in tokens:
        t = t.strip(".,;:()[]")
        if not t:
            continue
        # FTS5: prefix search with * helps with e.g. "cancel" -> "cancellation"
        parts.append(f'"{t}"')
    return " AND ".join(parts)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("query", help="search terms")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--phrase", action="store_true",
                    help="treat the query as an exact phrase")
    ap.add_argument("--source", help="restrict to one source id")
    args = ap.parse_args()

    if not DB_PATH.exists():
        print("index.db not found — run: python3 build_index.py", file=sys.stderr)
        return 1
    match = fts_query(args.query, args.phrase)
    if not match:
        print("Empty query.", file=sys.stderr)
        return 1

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    def run(match_expr, limit):
        sql = ("SELECT rowid, source_id, title, section, text, "
               "substr(text, 1, 120) AS head, "
               "snippet(chunks, 3, '>>', '<<', ' ... ', 40) AS snip, "
               "bm25(chunks) AS score FROM chunks "
               "WHERE chunks MATCH ?")
        params = [match_expr]
        if args.source:
            sql += " AND source_id = ?"
            params.append(args.source)
        sql += " ORDER BY score LIMIT ?"
        params.append(limit)
        return con.execute(sql, params).fetchall()

    def boosted_key(r, tokens):
        hay = ((r["section"] or "") + " " + (r["head"] or "")).lower()
        return 0 if any(t in hay for t in tokens) else 1

    rows = run(match, args.limit * 4)
    if rows:
        # Boost chunks where a query token appears in the section heading
        # or at the very start of the chunk, so e.g. "4013" surfaces the
        # Schedule 4 criterion itself rather than a passing list-mention.
        tokens = [t.lower() for t in
                  args.query.replace('"', "").split() if len(t) > 1]
        rows = sorted(rows, key=lambda r: (boosted_key(r, tokens), r["score"]))
        rows = rows[:args.limit]
    if not rows and not args.phrase:
        # Fallback: legislation rarely writes "PIC 4013" — the number and
        # the words live in different chunks. Retry as OR so at least the
        # numbered criterion is found. Single-letter tokens (e.g. "C" in
        # "bridging visa C") are dropped here: they match almost every
        # chunk and wreck the ranking. Results are ranked first by how
        # many distinct query terms the chunk contains.
        tokens = [t.strip(".,;:()[]") for t in args.query.replace('"', "").split()
                  if t.strip(".,;:()[]") and len(t.strip(".,;:()[]")) > 1]
        if len(tokens) > 1:
            or_match = " OR ".join(f'"{t}"' for t in tokens)
            rows = run(or_match, args.limit * 4)
            if rows:
                print(f"(no chunk contains all of: {args.query} — showing "
                      f"chunks matching any term)\n")
                tokens_l = [t.lower() for t in tokens]

                def coverage(r):
                    hay = ((r["section"] or "") + " " + (r["text"] or "")).lower()
                    return sum(1 for t in tokens_l if t in hay)

                rows = sorted(rows, key=lambda r: (-coverage(r),
                                                   boosted_key(r, tokens_l),
                                                   r["score"]))
                rows = rows[:args.limit]
    if not rows:
        print(f"No results for: {args.query}")
        return 0
    for r in rows:
        print("=" * 78)
        print(f"[{r['rowid']}] {r['title']}")
        if r["section"]:
            print(f"Section: {r['section']}")
        print(f"Source: {r['source_id']}   (score {r['score']:.2f})")
        print(f"...{r['snip']}...")
    print("=" * 78)
    print(f"{len(rows)} result(s). Full chunk text: "
          f"python3 show_chunk.py <rowid>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
