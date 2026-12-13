"""Unit: ``normalize_client_name`` and the token-contiguous client match.

Spec: client-document-inventory §normalizacion-determinista-de-nombres-de-cliente
Design: D4.

The match is over WHOLE TOKENS, never over characters: ``lope`` is a character
substring of ``lopez hermanos`` and MUST NOT match it (mutation: replace the
token check by ``in`` on the strings, the third parametrized case must go red).
"""

from __future__ import annotations

import pytest

from mobeats_kb.domain.value_objects.client_name import (
    client_names_match,
    contains_token_sequence,
    normalize_client_name,
)


@pytest.mark.parametrize(
    "raw",
    ["López Hnos. S.A.", "LOPEZ HERMANOS SA", "lopez  hermanos"],
)
def test_normalize_client_name_collapses_variants(raw: str) -> None:
    assert normalize_client_name(raw) == "lopez hermanos"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Pérez & Cía", "perez y compania"),
        ("ÁRBOL  Ñandú", "arbol nandu"),  # diacritics and case
        ("Ｆｕｌｌ　Ｗｉｄｔｈ", "full width"),  # NFKC folds full-width forms
        ("Acme Corp S.A.U.", "acme"),  # trailing suffixes are stripped repeatedly
        ("Acme S R L", "acme"),
        ("Foo Ltda", "foo"),
        ("Corp", "corp"),  # a name that IS a suffix is never reduced to nothing
        ("   ", ""),
        ("", ""),
    ],
)
def test_normalize_client_name_rules(raw: str, expected: str) -> None:
    assert normalize_client_name(raw) == expected


def test_normalize_client_name_is_idempotent() -> None:
    once = normalize_client_name("López Hnos. & Cía S.A.")
    assert normalize_client_name(once) == once


@pytest.mark.parametrize(
    ("mention", "expected"),
    [
        ("lopez", True),
        ("lopez hermanos sur", True),
        ("lopez hermanos", True),
        ("lope", False),  # a character substring, not a token
        ("hermanos lopez", False),  # same tokens, not contiguous in that order
        ("", False),
    ],
)
def test_client_match_is_token_contiguous_and_bidirectional(mention: str, expected: bool) -> None:
    alias = "lopez hermanos"
    assert client_names_match(mention, alias) is expected
    assert client_names_match(alias, mention) is expected  # bidirectional


def test_client_names_match_normalizes_both_sides() -> None:
    assert client_names_match("LÓPEZ Hnos.", "Lopez Hermanos S.A.")


def test_contains_token_sequence_is_contiguous_and_whole_token() -> None:
    assert contains_token_sequence("bm lopez hermanos brd", "lopez hermanos")
    assert not contains_token_sequence("lopez de hermanos", "lopez hermanos")
    assert not contains_token_sequence("lopezz hermanos", "lopez hermanos")
    assert not contains_token_sequence("anything", "")
