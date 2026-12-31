# law-corpus-builder

Build a local law library your agent actually owns: official register text in, cited answers out.

Hosted assistants change terms, forget, and blend sources. A local corpus built from the official register compounds — every shelf built the same way makes the next shelf cheaper, and the whole library survives any platform.

## The recipe

1. **Source** — the official legislation register only, full text, current compilation. Never a summary, never a third-party copy, never a model's recollection of the Act.
2. **Record** — every source is described in `sources.json`: its title, its register URL, the compilation/version the register says it is (`as_at`), and the day it was retrieved. If the law changes, the corpus knows which version it holds.
3. **Build** — `python3 build_index.py` extracts clean text, chunks along the text's own structure (~1,500 chars with the nearest Part/Division/section heading attached), and builds a SQLite FTS5 index (`index.db`). No per-query cost, no external service, nothing about your questions leaves your machine.
4. **Search** — `python3 search.py "unpaid wages overtime"`, `--phrase` for exact phrases, `--source` to restrict to one instrument. `show_chunk.py <rowid>` prints a full chunk. Always cite the source title + section when quoting.
5. **Answer discipline** — whatever fronts the corpus (an agent skill, a chat, a script) may only answer from retrieved chunks, cites the section, and says plainly "that is not in the corpus" when it is not. A confident answer with no chunk behind it is a defect, not a style.
6. **Verification** — before a corpus is called *built*, it must pass test questions whose answers you already know: the top hit has to be the section that genuinely answers, not a keyword neighbour. A corpus that fails its own test questions is a pile of text, not a library.

## Case law

Case law is deliberately **not** in these corpora. The main case-law source in Australia (AustLII) prohibits automated access to its collection, so decisions are read in the browser, one at a time, like a human researcher. The corpus holds legislation and official guidance; the reading of cases stays a reading.

## Bulk data

For bulk Australian law, the [Open Australian Legal Corpus](https://github.com/isaacus-dev/open-australian-legal-corpus-creator) publishes downloadable shards. Use them as a bulk source where they cover the instrument you need — and check each instrument against the register's current compilation before it goes on your shelf, because an open corpus can lag an amendment. Where the shard is stale, the register text wins.

## Files

- `build_index.py` — extraction, chunking, FTS5 indexing (manifest-driven via `sources.json`)
- `search.py` — ranked keyword/phrase search with snippets and chunk ids
- `show_chunk.py` — print one full chunk by id
- `sources.example.json` — a manifest template; copy it to `sources.json` and describe your own sources

## Licence

The code in this repository is MIT. The legislation texts you index with it belong to the issuing registers under their own terms — this repo ships tools, not law.

## Who

Built and used by [@hamzatafensw](https://github.com/hamzatafensw) and his Muse, in the open, as part of a project board where methods are shared and personal matters never are.
