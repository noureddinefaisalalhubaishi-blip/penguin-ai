# Local knowledge

Answers about the owner's own files are answered from those files, and every
fact says which file and chunk it came from. This document settles how, and what
is still approximate.

## 1. Scope

The library reads **one folder**: `~/.penguin/documents` by default. A path that
resolves outside it is refused and the refusal is audited, so the knowledge base
can never be used to read the rest of the machine. Resolved paths are compared,
not strings, so `..` and symlinks cannot escape.

## 2. Ingestion

| Format | How | State |
|---|---|---|
| `.md`, `.markdown`, `.txt`, `.rst` | read as UTF-8, errors replaced | built |
| `.pdf` | content streams, uncompressed or Flate, standard library only | built |
| scanned PDF / image | refused: OCR is not implemented | stated |
| encrypted PDF | refused | stated |

A file that cannot be read is reported in `failed` with its reason. It is never
silently skipped, because a silently skipped document looks like an empty one.

## 3. Chunking

Text is split on blank lines into chunks of about 800 characters. A paragraph is
never cut mid-way, and one paragraph carries into the next chunk so a sentence
spanning a boundary is still found. A PDF page break is a paragraph break.

## 4. Embeddings and search

The embedder is a **hashed bag of words**, 256 dimensions, unit length,
deterministic and local. It matches words, not meaning: a paraphrase will be
missed. That is written in `penguin/knowledge/embeddings.py`, not hidden here.
Search scores every chunk by cosine similarity, drops anything below `0.06`, and
returns the best few. Stopwords are removed from the query only.

## 5. Citations

Every source is named `path#chunk-n` and labelled `[S1]`, `[S2]` for the turn. The
context given to the model carries the label and the text, and says that anything
without a label is an assumption. Verification then checks the answer:

- documents were retrieved and the answer cites none: **fails**;
- documents were retrieved and the answer cites a label: passes that check;
- nothing was retrieved and the answer says "the document says": **fails**.

`GET /api/v1/knowledge/search` returns the same sources with their text, scores
and citations, and says `found: false` with a note when nothing matched.

## 6. Privacy

- No document, chunk, query or embedding leaves the machine.
- The only file `penguin/` imports an HTTP client in is `model/adapter.py`; an
  inspection test fails the suite if that changes.
- Exports include the document list; the erase removes documents and chunks. The
audit log records imports, ingest, reindex, deletions, refusals and source use by
count, never by content.

## 7. Controls

| Action | Route |
|---|---|
| import one file | `POST /api/v1/knowledge/import` |
| read the whole folder | `POST /api/v1/knowledge/ingest` |
| rebuild after outside changes | `POST /api/v1/knowledge/reindex` |
| search | `GET /api/v1/knowledge/search?q=` |
| list documents | `GET /api/v1/knowledge` |
| delete one document | `DELETE /api/v1/knowledge/{id}` |

Reindexing throws away the whole index and rebuilds it from the files, so the
database is never the only copy of what a document says.

## 8. Known limits

1. Hashed embeddings match words, not meaning; a real local embedding model is a
   Phase 2 item.
2. No reranking and no cross-encoder: the order is cosine similarity only.
3. PDF text loses layout, fonts, ligatures and column order; OCR is not built.
4. No incremental indexing: reindexing rebuilds everything.
5. Chunk size is fixed at 800 characters with no document-type awareness.
