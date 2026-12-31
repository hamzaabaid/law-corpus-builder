#!/usr/bin/env python3
"""Build a local law corpus: official register text in, SQLite FTS5 index out.

Part of law-corpus-builder. The method, in short:
  1. Download full texts from the official legislation register into
     sources/ (HTML or plain text). Never summaries, never third-party
     copies, never a model's recollection of the Act.
  2. Describe every source in sources.json: id, file, title, url,
     as_at (the compilation / version the register says it is),
     retrieved (the day you took it), kind ("legislation" or "guidance").
  3. Run this script. It extracts clean text, chunks along the text's own
     structure (~1500 chars, nearest heading attached), and builds a
     SQLite FTS5 index at index.db.

Rebuild:  python3 build_index.py
Search:   python3 search.py "your question in keywords"
"""
import html
import json
import re
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES_DIR = HERE / "sources"
DB_PATH = HERE / "index.db"
MANIFEST_PATH = HERE / "sources.json"

# ---------------------------------------------------------------- extraction

def strip_html(h: str) -> str:
    """Remove scripts/styles/tags; unescape entities; normalise whitespace."""
    h = re.sub(r"<script.*?</script>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<style.*?</style>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<!--.*?-->", " ", h, flags=re.S)
    # block elements -> newlines so paragraphs survive
    h = re.sub(r"</(p|div|li|tr|h[1-6]|section|article|table|ul|ol|br)>", "\n", h, flags=re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    h = html.unescape(h)
    h = h.replace("\xa0", " ")
    h = re.sub(r"[ \t]+", " ", h)
    h = re.sub(r"\n\s*\n+", "\n\n", h)
    return h.strip()


def extract_legislation(path: Path) -> str:
    """Full text of a register EPUB/HTML file, minus front-matter metadata."""
    text = strip_html(path.read_text(encoding="utf-8", errors="ignore"))
    # Drop the machine metadata block that precedes "Compilation No."
    i = text.find("Compilation No.")
    if i > 0:
        text = text[i:]
    return text


def extract_html(path: Path) -> str:
    return strip_html(path.read_text(encoding="utf-8", errors="ignore"))


def extract_plain(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore").strip()


EXTRACTORS = {"legislation": extract_legislation, "guidance": extract_html}


def extract(entry) -> str:
    path = SOURCES_DIR / entry["file"]
    if not path.exists():
        return ""
    if path.suffix == ".txt":
        return extract_plain(path)
    return EXTRACTORS[entry["kind"]](path)


# ---------------------------------------------------------------- chunking

HEADING_RE = re.compile(
    r"^(Part\s+\d+[A-Z]?|Division\s+\d+[A-Z]?|Subdivision\s+[A-Z]+"
    r"|Schedule\s+\d+[A-Z]?|Subclass\s+\d+|\d+[A-Z]{0,3}\s+\S|"
    r"Chapter\s+\d+|\d+\.\d+\s+\S).{0,110}$"
)

CHUNK_CHARS = 1500

_BANNED_HEADING_WORDS = ("Volume", "Endnotes", "Column", "Contents",
                          "Methods", "Timing rule", "Item ")


def heading_of(para: str):
    """Return the heading text for a paragraph, or '' if it is not one.

    Only the first line is considered, so multi-line table rows and TOC
    entries are not mistaken for headings.
    """
    lines = [ln.strip() for ln in para.split("\n") if ln.strip()]
    if not lines:
        return ""
    first = lines[0]
    if any(w in first for w in _BANNED_HEADING_WORDS):
        return ""
    if HEADING_RE.match(first) and len(first) <= 120:
        # bare-number first line (e.g. "36") -> include the title line
        if re.fullmatch(r"\d+[A-Z]{0,3}", first) and len(lines) > 1:
            return first + " " + lines[1]
        return first
    if (len(lines) == 1 and len(first) <= 60
            and len(first.split()) <= 5
            and not first.endswith((".", ",", ";", ":"))):
        return first
    return ""


def _sentences(para: str):
    """Split a paragraph into sentences; hard-split any over-long sentence."""
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\(\"\'])", para)
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        while len(p) > CHUNK_CHARS:
            out.append(p[:CHUNK_CHARS])
            p = p[CHUNK_CHARS:]
        if p:
            out.append(p)
    return out


def chunk_text(text: str):
    """Yield (section, chunk_text) tuples.

    Legislation texts are line-based (one subsection or heading per line,
    no blank lines), so chunking works line by line: each line is checked
    as a possible heading, split into sentences, and accumulated into
    chunks of ~1500 chars.
    """
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    chunks = []
    cur = []
    cur_len = 0
    section = ""
    for ln in lines:
        h = heading_of(ln)
        if h:
            section = h
        for s in _sentences(ln):
            if cur_len + len(s) + 1 > CHUNK_CHARS and cur:
                chunks.append((section, " ".join(cur)))
                cur, cur_len = [], 0
            cur.append(s)
            cur_len += len(s) + 1
    if cur:
        chunks.append((section, " ".join(cur)))
    return chunks


# ---------------------------------------------------------------- build

def main():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.execute("CREATE TABLE sources (id TEXT PRIMARY KEY, title TEXT, "
                "url TEXT, retrieved TEXT, as_at TEXT, kind TEXT)")
    con.execute("CREATE VIRTUAL TABLE chunks USING fts5("
                "source_id, title, section, text, "
                "tokenize='unicode61')")
    for entry in manifest:
        text = extract(entry)
        out_txt = SOURCES_DIR / (Path(entry["file"]).stem + ".txt")
        if entry["file"].endswith(".html"):
            out_txt.write_text(text, encoding="utf-8")
        if not text:
            print(f"SKIP (no text extracted): {entry['id']}")
            continue
        con.execute("INSERT INTO sources VALUES (?,?,?,?,?,?)",
                    (entry["id"], entry["title"], entry["url"],
                     entry.get("retrieved", ""), entry["as_at"],
                     entry["kind"]))
        chunks = chunk_text(text)
        for section, chunk in chunks:
            con.execute("INSERT INTO chunks VALUES (?,?,?,?)",
                        (entry["id"], entry["title"], section, chunk))
        print(f"{entry['id']}: {len(text):,} chars -> {len(chunks)} chunks")
    con.execute("INSERT INTO chunks(chunks) VALUES ('optimize')")
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    m = con.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    print(f"\nIndexed {n} chunks from {m} sources.")
    con.close()


if __name__ == "__main__":
    sys.exit(main())
