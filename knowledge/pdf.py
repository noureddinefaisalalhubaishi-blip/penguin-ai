"""Text from a PDF, with the standard library only.

No external package, no service: PDF text is pulled from the content streams the
file already carries. That keeps ingestion local, which is the point.

The extractor is deliberately small, and its limits are stated rather than
discovered later:

- it reads uncompressed and Flate-compressed content streams;
- it keeps string literals drawn by text operators, so layout, fonts, ligatures,
  column order and reading order are approximations;
- it refuses encrypted files and files with no extractable text (a scan or an
  image), with a message that says which, instead of returning an empty
  document that looks successfully ingested.
"""

from __future__ import annotations

import re
import zlib

_STREAM = re.compile(rb"stream\r?\n", re.S)
_LITERAL = re.compile(rb"\((?:\\.|[^\\()])*\)", re.S)
_ESCAPES = {
    b"\\n": b"\n",
    b"\\r": b"\r",
    b"\\t": b"\t",
    b"\\b": b"\b",
    b"\\f": b"\f",
    b"\\(": b"(",
    b"\\)": b")",
    b"\\\\": b"\\",
}


class UnsupportedPdf(ValueError):
    """Raised when a PDF cannot be read, with the reason said plainly."""


def _streams(data: bytes):
    position = 0
    while True:
        match = _STREAM.search(data, position)
        if match is None:
            return
        start = match.end()
        end = data.find(b"endstream", start)
        if end == -1:
            return
        yield data[start:end].rstrip(b"\r\n")
        position = end + len(b"endstream")


def _decode(raw: bytes) -> bytes:
    try:
        return zlib.decompress(raw)
    except zlib.error:
        return raw


def _unescape(literal: bytes) -> str:
    body = literal[1:-1]
    for escaped, plain in _ESCAPES.items():
        body = body.replace(escaped, plain)
    body = re.sub(rb"\\([0-7]{1,3})", lambda m: bytes([int(m.group(1), 8) & 0xFF]), body)
    return body.decode("latin-1")


def _text_of(stream: bytes) -> str:
    if b"BT" not in stream:
        return ""
    pieces = [_unescape(match.group(0)) for match in _LITERAL.finditer(stream)]
    return " ".join(piece for piece in pieces if piece.strip())


def extract_text(data: bytes) -> str:
    """All the text the PDF carries, or a stated refusal."""
    if not data.startswith(b"%PDF"):
        raise UnsupportedPdf("This file is not a PDF.")
    if b"/Encrypt" in data:
        raise UnsupportedPdf("Encrypted PDFs are not read yet.")

    pages: list[str] = []
    for raw in _streams(data):
        text = _text_of(_decode(raw))
        if text.strip():
            pages.append(text.strip())
    if not pages:
        raise UnsupportedPdf(
            "No extractable text: the PDF is probably a scan or an image, and OCR "
            "is not implemented yet."
        )
    return "\n\n".join(pages)
