#!/usr/bin/env python3
"""Print the full text of one indexed chunk by rowid.

Usage: python3 show_chunk.py 123
"""
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "index.db"


def main():
    if len(sys.argv) != 2:
        print("usage: python3 show_chunk.py <rowid>", file=sys.stderr)
        return 1
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    r = con.execute(
        "SELECT rowid, source_id, title, section, text FROM chunks "
        "WHERE rowid = ?", (int(sys.argv[1]),)).fetchone()
    if not r:
        print(f"No chunk {sys.argv[1]}", file=sys.stderr)
        return 1
    src = con.execute("SELECT url, as_at FROM sources WHERE id = ?",
                      (r["source_id"],)).fetchone()
    print(f"[{r['rowid']}] {r['title']}")
    if r["section"]:
        print(f"Section: {r['section']}")
    print(f"Source: {r['source_id']} | {src['url']} | As at: {src['as_at']}")
    print("-" * 78)
    print(r["text"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
