"""The local knowledge library, wired into the orchestrator.

Every answer that uses a document must say which one: a claim without a label is
an assumption, and verification fails it. The index is rebuilt from the files, so
the database is never the only copy of what a document says.
"""
