"""Our own secret scan, because GitHub's was switched off.

Switching the repository to private removed secret scanning and push protection:
GitHub only runs them on a private repository with Advanced Security enabled. The
guard therefore has to be here, and it has to fail a build rather than wait to be
noticed.

The scan is deliberately narrow and literal: a token that matches a known shape, or
a private key block, or an assignment that looks like a real credential in source.
It is not a replacement for a person looking; it is the part that can refuse a
commit by itself. `.env.example` is a template and is excluded by name; a `.env`
file is never read, and the test fails if one exists at all.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv", "vendor"}
ALLOWED_NAMES = {".env.example", ".env.sample", ".env.template"}

# Shapes that are a credential wherever they appear, anywhere in a file.
TOKEN_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"gho_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xoxb-[0-9]{8,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]

# An assignment of something long enough to be a real value, in source code.
ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|secret|password|passwd|access[_-]?token)\b\s*[:=]\s*"
    r"['\"]([^'\"\s]{16,})['\"]"
)
BENIGN = re.compile(r"(?i)(test|example|placeholder|dummy|fake|sample|your[_-]|change[_-]?me|xxx)")

TEXT_SUFFIXES = {
    ".py", ".md", ".txt", ".toml", ".cfg", ".ini", ".json", ".yaml", ".yml",
    ".sh", ".html", ".css", ".js", ".ts", ".example", ".sample", ".template", "",
}


def _files() -> list[Path]:
    found: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        found.append(path)
    return found


def test_no_secret_material_is_committed():
    offenders: list[str] = []
    for path in _files():
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pattern in TOKEN_PATTERNS:
            match = pattern.search(text)
            if match:
                offenders.append(f"{path.relative_to(ROOT)}: {match.group(0)[:12]}…")
    assert offenders == [], f"secret-shaped material in the repository: {offenders}"


def test_no_credential_assignments_in_source():
    offenders: list[str] = []
    for path in _files():
        if path.suffix.lower() not in {".py", ".toml", ".cfg", ".ini", ".json", ".yaml", ".yml", ".sh"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for match in ASSIGNMENT.finditer(text):
            value = match.group(2)
            if BENIGN.search(value) or BENIGN.search(match.group(1)):
                continue
            offenders.append(f"{path.relative_to(ROOT)}: {match.group(1)}")
    assert offenders == [], f"credential-shaped assignments: {offenders}"


def test_no_env_file_or_key_material_in_the_tree():
    problems: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        parts = path.relative_to(ROOT).parts
        if any(part in SKIP_DIRS for part in parts):
            continue
        name = path.name
        if name in ALLOWED_NAMES:
            continue
        if name.startswith(".env"):
            problems.append(f"{path.relative_to(ROOT)} is a real .env file")
        if path.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}:
            problems.append(f"{path.relative_to(ROOT)} looks like key material")
        if name in {"id_rsa", "id_ed25519", "owner.key"}:
            problems.append(f"{path.relative_to(ROOT)} looks like a private key")
    assert problems == [], problems
