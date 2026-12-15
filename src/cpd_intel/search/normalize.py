"""Text normalisation shared by the codebook compiler and the matcher.

Matching happens on normalised text only (lowercase, accents stripped, apostrophes and
dash variants unified, whitespace collapsed). Original text is always kept for display.
"""

from __future__ import annotations

import re
import unicodedata

_APOSTROPHES = re.compile(r"['‘’ʼ´`]")
_DASHES = re.compile(r"[‐-―−­-]")
_WS = re.compile(r"\s+")


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize(text: str) -> str:
    text = strip_accents(text).lower()
    text = _APOSTROPHES.sub(" ", text)
    text = _DASHES.sub("-", text)
    return _WS.sub(" ", text).strip()


def term_to_pattern(term: str) -> str:
    """Compile one codebook term into a regex pattern over normalised text."""
    if term.startswith("regex:"):
        return term[len("regex:") :]
    words = [w for w in re.split(r"[\s\-]+", normalize(term)) if w]
    if not words:
        raise ValueError(f"Empty codebook term: {term!r}")
    parts: list[str] = []
    for i, word in enumerate(words):
        if word.endswith("*"):
            parts.append(re.escape(word[:-1]) + r"\w*")
        elif i == len(words) - 1:
            parts.append(re.escape(word) + r"(?:s|es)?")
        else:
            parts.append(re.escape(word))
    return r"(?<!\w)" + r"[\s\-]+".join(parts) + r"(?!\w)"
