"""Deterministic normalization and matching of client names.

Pure domain code: stdlib only, no I/O, no clock, no randomness.

Spec: client-document-inventory §normalizacion-determinista-de-nombres-de-cliente
Design: D4.

``normalize_client_name`` applies, in order: NFKC, casefold, strip diacritics,
every non-alphanumeric character to a space, token substitutions (``hnos`` ->
``hermanos``, ``cia`` -> ``compania``, ``&`` -> ``y``), strip trailing corporate
suffixes, collapse spaces.

``&`` is mapped to ``y`` BEFORE the non-alphanumeric step. Applied after it
(the literal order of the spec text) the rule would be dead code: by then ``&``
is already a space and "Perez & Cia" would lose its conjunction. The observable
contract (``perez y compania``) is the one implemented.

A match is over WHOLE TOKENS, never over characters: ``lope`` is a substring of
``lopez hermanos`` but not a token sequence of it.
"""

from __future__ import annotations

import re
import unicodedata

#: Token-level substitutions, applied after the non-alphanumeric collapse.
_TOKEN_SUBSTITUTIONS = {"hnos": "hermanos", "cia": "compania"}

#: Trailing corporate suffixes, as token tuples (``S.A.`` normalizes to ``s a``).
_SUFFIXES: tuple[tuple[str, ...], ...] = (
    ("s", "a", "u"),
    ("s", "r", "l"),
    ("s", "a"),
    ("sa",),
    ("srl",),
    ("sas",),
    ("ltda",),
    ("inc",),
    ("llc",),
    ("corp",),
    ("ltd",),
)

_NON_ALNUM = re.compile(r"[^0-9a-z]+")


def _strip_diacritics(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _strip_trailing_suffixes(tokens: list[str]) -> list[str]:
    """Drop trailing suffixes repeatedly, never reducing the name to nothing."""
    changed = True
    while changed:
        changed = False
        for suffix in _SUFFIXES:
            size = len(suffix)
            if len(tokens) > size and tuple(tokens[-size:]) == suffix:
                tokens = tokens[:-size]
                changed = True
                break
    return tokens


def normalize_client_name(name: str) -> str:
    """Return the canonical comparison form of ``name`` (empty if nothing alphanumeric)."""
    text = unicodedata.normalize("NFKC", name).casefold()
    text = _strip_diacritics(text)
    text = text.replace("&", " y ")
    text = _NON_ALNUM.sub(" ", text)
    tokens = [_TOKEN_SUBSTITUTIONS.get(token, token) for token in text.split()]
    return " ".join(_strip_trailing_suffixes(tokens))


def contains_token_sequence(haystack: str, needle: str) -> bool:
    """Whether ``needle``'s tokens appear contiguously, whole, inside ``haystack``'s.

    Both arguments are expected to be already normalized. An empty ``needle``
    never matches.
    """
    needle_tokens = needle.split()
    if not needle_tokens:
        return False
    hay_tokens = haystack.split()
    size = len(needle_tokens)
    return any(
        hay_tokens[start : start + size] == needle_tokens
        for start in range(len(hay_tokens) - size + 1)
    )


def client_names_match(mention: str, alias: str) -> bool:
    """Whether two names match: one is a contiguous token sequence of the other.

    Bidirectional (``lopez`` matches ``lopez hermanos`` and the reverse). Both
    sides are normalized here, and normalization is idempotent, so already
    normalized input is fine.
    """
    left = normalize_client_name(mention)
    right = normalize_client_name(alias)
    if not left or not right:
        return False
    return contains_token_sequence(left, right) or contains_token_sequence(right, left)
