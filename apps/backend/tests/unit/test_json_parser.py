"""Unit tests for `JSONParser` — key-path flattening + the four-part memory bound.

Spec: openspec/changes/ingest-json-source-type/specs/ (capabilities
      `text-parsers` §json-parser and `json-ingestion-memory-bound`).
Design: design.md D1-D7. Behaviour (key-path rendering, root handling,
      bool-before-int, depth guard, error wrapping) is carried over from the
      reviewed reference implementation (`reference/json_parser.py.txt`); the
      budget itself is rewritten (json_bounds.FlattenBudget) to also charge
      prefix bytes (design.md D2/D3).

This module is organised in two waves, matching tasks.md's phase split:
    - Phase 2 (this file, core behaviour): key-path rendering, root handling,
      bool/null rendering, depth guard, error wrapping. Uses tiny fixtures far
      under every configured cap — no bound is expected to fire here.
    - Phase 3 (below, per-cap wiring): each of the 4 caps fires independently
      at shrunk values (`monkeypatch.setenv`), naming its own setting.
"""

from __future__ import annotations

import pytest

from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.json_parser import JSONParser
from tests.support import json_attack_corpus

# ---------------------------------------------------------------------------
# Key-path rendering / dot-indexed arrays / no-escaping collision
# ---------------------------------------------------------------------------


def test_nested_object_renders_dot_separated_key_path() -> None:
    parser = JSONParser()
    text = parser.parse(b'{"a": {"b": {"c": "value"}}}')
    assert text == "a.b.c: value"


def test_array_renders_dot_indexed_never_bracket_indexed() -> None:
    parser = JSONParser()
    text = parser.parse(b'{"items": [{"sku": "X1"}, {"sku": "X2"}]}')
    lines = text.split("\n")
    assert "items.0.sku: X1" in lines
    assert "items.1.sku: X2" in lines
    assert "[" not in text and "]" not in text


def test_flat_key_and_nested_key_collide_without_escaping() -> None:
    """{"a.b": 1} and {"a": {"b": 1}} both render `a.b: 1` — accepted, tested
    ambiguity (design.md / spec: no escaping)."""
    parser = JSONParser()
    assert parser.parse(b'{"a.b": 1}') == "a.b: 1"
    assert parser.parse(b'{"a": {"b": 1}}') == "a.b: 1"


def test_root_array_is_index_addressed() -> None:
    parser = JSONParser()
    text = parser.parse(b'["a", "b"]')
    lines = text.split("\n")
    assert "0: a" in lines
    assert "1: b" in lines


# ---------------------------------------------------------------------------
# Root handling: null / {} / [] -> "" ; bare scalar root -> bare value
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("raw", [b"null", b"{}", b"[]"])
def test_root_null_or_empty_container_yields_empty_string(raw: bytes) -> None:
    parser = JSONParser()
    assert parser.parse(raw) == ""


def test_bare_scalar_root_renders_the_bare_value_no_key_prefix() -> None:
    parser = JSONParser()
    assert parser.parse(b'"hello"') == "hello"
    assert parser.parse(b"42") == "42"


# ---------------------------------------------------------------------------
# Null leaf / boolean rendering
# ---------------------------------------------------------------------------


def test_internal_null_leaf_still_emits_its_line() -> None:
    parser = JSONParser()
    assert parser.parse(b'{"status": null}') == "status: null"


def test_booleans_render_as_json_literals_not_python_repr() -> None:
    parser = JSONParser()
    text = parser.parse(b'{"active": true, "flag": false}')
    lines = set(text.split("\n"))
    assert lines == {"active: true", "flag: false"}
    assert "True" not in text and "False" not in text


# ---------------------------------------------------------------------------
# Depth guard — hard reject, checked before descending
# ---------------------------------------------------------------------------


def _nest(depth: int) -> bytes:
    """Build `{"a": {"a": {... "a": 1 ...}}}` with `depth` container levels."""
    body = "1"
    for _ in range(depth):
        body = f'{{"a": {body}}}'
    return body.encode()


def test_nesting_at_configured_depth_succeeds() -> None:
    parser = JSONParser()
    # 100 containers (root..depth 100), leaf at depth 101 conceptually — the
    # DEEPEST CONTAINER is depth 100, which must be allowed.
    raw = _nest(100)
    text = parser.parse(raw)
    assert text == "a." * 99 + "a: 1"


def test_nesting_one_level_past_configured_depth_is_hard_rejected() -> None:
    parser = JSONParser()
    raw = _nest(101)
    with pytest.raises(ParseError, match="json_max_depth|depth"):
        parser.parse(raw)


# ---------------------------------------------------------------------------
# Error wrapping — no exception type other than ParseError escapes parse()
# ---------------------------------------------------------------------------


def test_malformed_json_raises_parse_error() -> None:
    parser = JSONParser()
    with pytest.raises(ParseError):
        parser.parse(b"{not valid json")


def test_invalid_utf8_bytes_raise_parse_error_not_unicode_decode_error() -> None:
    parser = JSONParser()
    with pytest.raises(ParseError):
        parser.parse(b'{"a": "\xc3"}')


def test_utf16_encoded_bytes_are_rejected_not_silently_auto_detected() -> None:
    """Review Unit 5, RISK-003: `json.loads(bytes)` auto-detects a BOM-prefixed
    UTF-16/32 payload via its own `detect_encoding` and decodes it
    transparently — this parser's own docstring claims "raw bytes that are
    not valid UTF-8 raise ParseError...not encoding auto-detection", which
    was FALSE for this input before this fix. `raw.decode("utf-8")` (strict,
    no BOM auto-detection) makes the documented contract true: only UTF-8
    is ever accepted, no other encoding is silently detected."""
    import json as json_module

    utf16_bytes = json_module.dumps({"a": 1}).encode("utf-16")
    parser = JSONParser()
    with pytest.raises(ParseError):
        parser.parse(utf16_bytes)


def test_oversized_integer_literal_raises_parse_error_not_bare_value_error() -> None:
    """CPython 3.12 limits int<->str conversion to 4300 digits; json.loads
    raises a bare ValueError for a 5000-digit integer literal."""
    parser = JSONParser()
    with pytest.raises(ParseError):
        parser.parse(b"9" * 5000)


def test_lone_surrogate_in_key_raises_parse_error_not_unicode_encode_error() -> None:
    """Review Unit 5, RISK-002: `json.loads(bytes)` decodes `b"\\xed\\xa0\\x80"`
    (the WTF-8/CESU-8 encoding of the lone surrogate code point U+D800) into
    a Python str containing that unpaired surrogate — CPython's `json`
    module does not reject it, even though a strict `.decode("utf-8")` on
    the SAME bytes would. `.encode("utf-8")` on that str later raises a bare
    `UnicodeEncodeError`; the `Parser` ABC contract (module docstring)
    forbids any exception other than `ParseError` from escaping `parse()`."""
    parser = JSONParser()
    with pytest.raises(ParseError):
        parser.parse(b'{"\xed\xa0\x80": 1}')


def test_lone_surrogate_in_value_raises_parse_error_not_unicode_encode_error() -> None:
    """Same defect (RISK-002), triggered via a leaf VALUE instead of a key —
    charged through `FlattenBudget.charge_output`'s own `.encode("utf-8")`
    rather than the key-path prefix's."""
    parser = JSONParser()
    with pytest.raises(ParseError):
        parser.parse(b'{"a": "\xed\xa0\x80"}')


def test_lone_surrogate_in_bare_scalar_root_raises_parse_error() -> None:
    """Same defect (RISK-002), at the bare-scalar-root path (no `_flatten`
    call at all — `charge_output` is called directly on the rendered root
    value)."""
    parser = JSONParser()
    with pytest.raises(ParseError):
        parser.parse(b'"\xed\xa0\x80"')


# ===========================================================================
# Phase 3 — bound wiring, per-cap tests at shrunk caps (design.md D1-D3)
#
# Each of the 4 caps must fire INDEPENDENTLY, with an error message naming
# its own setting, and abort within one unit of crossing. `monkeypatch.setenv`
# shrinks one cap at a time; tests/conftest.py's autouse fixture already
# clears the get_settings lru_cache, so no extra fixture plumbing is needed.
# ===========================================================================


def test_input_over_shrunk_input_cap_names_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JSON_MAX_INPUT_BYTES", "10")
    parser = JSONParser()
    with pytest.raises(ParseError, match="json_max_input_bytes"):
        parser.parse(b'{"a": "this is more than 10 bytes"}')


def test_depth_over_shrunk_depth_cap_names_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JSON_MAX_DEPTH", "2")
    parser = JSONParser()
    with pytest.raises(ParseError, match="json_max_depth"):
        parser.parse(_nest(3))


def test_leaves_over_shrunk_leaf_cap_names_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JSON_MAX_LEAVES", "2")
    parser = JSONParser()
    with pytest.raises(ParseError, match="json_max_leaves"):
        parser.parse(b"[0, 0, 0, 0]")


def test_output_over_shrunk_output_cap_names_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JSON_MAX_OUTPUT_BYTES", "5")
    parser = JSONParser()
    with pytest.raises(ParseError, match="json_max_output_bytes"):
        parser.parse(b'{"a": "a value clearly longer than five bytes"}')


def test_prefix_over_shrunk_prefix_cap_names_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The escalated defect: a document with ONE leaf and small final output
    (neither `json_max_leaves` nor `json_max_output_bytes` can see it) must
    still be rejected once its recursively-constructed key-path prefixes
    cross `json_max_prefix_bytes` — design.md D2/D3."""
    monkeypatch.setenv("JSON_MAX_PREFIX_BYTES", "50")
    monkeypatch.setenv("JSON_MAX_DEPTH", "200")
    parser = JSONParser()
    # 20 levels of a 10-byte key each -> prefix bytes cross 50 long before the
    # single leaf is ever rendered (leaf/output caps stay generous).
    raw = b'{"aaaaaaaaaa": ' * 20 + b"1" + b"}" * 20
    with pytest.raises(ParseError, match="json_max_prefix_bytes"):
        parser.parse(raw)


# ===========================================================================
# Phase 4 — Attack corpus: proposal.md's 6 measured shapes + design.md D7's
# empty-container-fanout addition. Each shape carries its expected verdict.
# ===========================================================================

# Derived from Settings at IMPORT time (review Unit 5/RELI-004-style fix) —
# never a hardcoded literal that silently drifts from the shipped default.
_CAP = get_settings().json_max_input_bytes


def _install_json_loads_spy(monkeypatch: pytest.MonkeyPatch) -> dict[str, bool]:
    """Patch `json.loads` to record whether it was ever called, while still
    delegating to the real implementation (spec scenarios require asserting
    `json.loads` never runs for input rejected by the pre-parse cap)."""
    import json as json_module

    called = {"loads": False}
    original_loads = json_module.loads

    def _spy(*args: object, **kwargs: object) -> object:
        called["loads"] = True
        return original_loads(*args, **kwargs)

    monkeypatch.setattr(json_module, "loads", _spy)
    return called


# Corpus builders live in tests/support/json_attack_corpus.py (review Unit 6:
# previously triplicated with divergent parameters across this module,
# test_json_memory_ceiling.py, and test_json_time_ceiling.py).


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(
            json_attack_corpus.array_of_at_least(b"[0]", _CAP),
            id="array-of-arrays-sibling-amplification",
        ),
        pytest.param(
            json_attack_corpus.array_of_at_least(b'{"a":1}', _CAP), id="array-of-small-objects"
        ),
        pytest.param(
            json_attack_corpus.array_of_at_least(b'"ab"', _CAP),
            id="single-container-array-of-strings",
        ),
        pytest.param(json_attack_corpus.array_of_at_least(b"0", _CAP), id="many-tiny-leaves"),
    ],
)
def test_corpus_shapes_1_to_4_rejected_before_decoding(
    raw: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shapes 1-4 (array-of-arrays / array-of-small-objects /
    single-container-array-of-strings / many-tiny-leaves), each sized over
    `json_max_input_bytes`, are rejected by the PRE-PARSE cap alone —
    `json.loads` is never invoked."""
    assert len(raw) > _CAP, "fixture must exceed json_max_input_bytes to exercise this cap"

    called = _install_json_loads_spy(monkeypatch)
    parser = JSONParser()
    with pytest.raises(ParseError, match="json_max_input_bytes"):
        parser.parse(raw)
    assert called["loads"] is False, "json.loads must never run for input over the pre-parse cap"


def test_corpus_shape_5_deep_nesting_large_keys_rejected_before_decoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deep nesting (100 levels) with large keys — the shape of the escalated
    attack that was measured to peak at 1331 MiB in a prior review — sized
    over `json_max_input_bytes`, rejected by the PRE-PARSE cap alone. The
    flatten-time prefix cap (`json_max_prefix_bytes`) is exercised separately
    (the shrunk-cap test above, and shape 7 below at shipped defaults)."""
    raw = json_attack_corpus.deep_nested_large_keys()
    assert len(raw) > _CAP, "fixture must exceed json_max_input_bytes to exercise this cap"

    called = _install_json_loads_spy(monkeypatch)
    parser = JSONParser()
    with pytest.raises(ParseError, match="json_max_input_bytes"):
        parser.parse(raw)
    assert called["loads"] is False, "json.loads must never run for input over the pre-parse cap"


def test_corpus_shape_8_nested_lists_rejected_before_decoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review Unit 1 (RISK-001) addition: deeply-nested single-element lists
    are the STRUCTURAL worst-case json.loads parse-amplification shape
    (~45x, not the ~25x sibling-array shapes 1-4 use) — each nesting level
    costs only 2 raw bytes but allocates a full CPython list object. Sized
    over `json_max_input_bytes`, rejected by the PRE-PARSE cap alone, same as
    every other shape in this corpus — `json.loads` never runs. The AT-CAP
    (not oversized) counterpart, proving peak memory stays under the 300 MiB
    ceiling, lives in tests/unit/test_json_memory_ceiling.py."""
    raw = json_attack_corpus.nested_lists(depth=_CAP + 100)
    assert len(raw) > _CAP, "fixture must exceed json_max_input_bytes to exercise this cap"

    called = _install_json_loads_spy(monkeypatch)
    parser = JSONParser()
    with pytest.raises(ParseError, match="json_max_input_bytes"):
        parser.parse(raw)
    assert called["loads"] is False, "json.loads must never run for input over the pre-parse cap"


def test_corpus_shape_6_one_giant_cheap_string_is_accepted() -> None:
    """A single large, cheap-to-render string leaf must NOT be rejected by
    any part of the bound — the false-positive guard (spec
    `json-large-benign-document-not-rejected`)."""
    raw = json_attack_corpus.giant_benign_string(max_bytes=_CAP)
    assert len(raw) <= _CAP, "fixture must stay under json_max_input_bytes (legitimate document)"
    big_string = raw[len(b'{"body": "') : -len(b'"}')].decode()

    parser = JSONParser()
    text = parser.parse(raw)
    assert text == f"body: {big_string}"


def test_corpus_shape_7_empty_container_fanout_rejected_via_prefix_cap() -> None:
    """`{"<~4 MiB key>": {"0": {}, "1": {}, ...}}` — ZERO leaves, ZERO output
    bytes (every value is an empty dict) — design.md D7. `json_max_leaves`
    and `json_max_output_bytes` are structurally blind to this shape by
    construction; only `json_max_prefix_bytes` sees it, because the SAME
    ~4 MiB outer-key prefix length is charged again on every sibling edge
    (design.md D2: the charge is per-EDGE, a cumulative running total across
    every edge ever visited — never reset per level or per node).

    This fixture uses only 20 siblings, not the ~296k design.md's own
    vulnerability MEASUREMENT used against the retired, uncapped reference:
    because the charge is cumulative across all edges, the ~4 MiB outer-key
    charge is added again on every sibling's edge, so the running total
    crosses `json_max_prefix_bytes` (33_554_432) after ~7 siblings at this
    key size (verified: charging trace computed and confirmed in this
    session). A fixture sized dynamically to the cap (200,213 siblings at 6 MiB) is used
    separately in tests/unit/test_json_time_ceiling.py, where its purpose is
    to pin the CPU-DoS regression (catching a future removal/reordering of
    the `charge_prefix` call) rather than just proving current correctness.
    """
    # ~4 MiB outer key, matching design.md D7's shape.
    raw = json_attack_corpus.empty_container_fanout(outer_key_bytes=4_194_304, sibling_count=20)
    assert len(raw) < _CAP, "fixture must stay strictly under json_max_input_bytes"

    parser = JSONParser()
    with pytest.raises(ParseError, match="json_max_prefix_bytes"):
        parser.parse(raw)


def test_payload_at_or_under_input_cap_proceeds_to_decoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A well-formed JSON document at or under `json_max_input_bytes`
    proceeds to `json.loads` — the pre-parse cap does not block legitimate
    input."""
    called = _install_json_loads_spy(monkeypatch)
    JSONParser().parse(b'{"a": 1}')
    assert called["loads"] is True


# ---------------------------------------------------------------------------
# Los DOS ataques del corpus, a los DEFAULTS QUE SE ENVÍAN.
#
# Hallazgos CRITICAL-1 y CRITICAL-2 del verify. El código ya los rechazaba
# correctamente — verificado ejecutando — pero NINGÚN test lo afirmaba:
#
#   - La forma 5 de arriba (`test_...over_input_cap...`) usa un fixture que
#     EXCEDE `json_max_input_bytes`, así que lo ataja el cap de pre-parseo y
#     nunca llega al aplanado. Su docstring dice que el cap de prefijo "se
#     ejercita por separado", y ese separado consumía el fixture correcto con
#     `except ParseError: pass`, sin afirmar nada.
#   - El cap de hojas solo se probaba con `JSON_MAX_LEAVES=2` por monkeypatch,
#     nunca con el default de 500.000 que realmente se despliega.
#
# Un cap probado únicamente con su valor encogido no prueba que el valor
# ENVIADO sirva. Y el ataque del prefijo es, literalmente, el que hizo escalar
# el review anterior de este cambio: no puede quedar sin aserción.
# ---------------------------------------------------------------------------


def test_deep_large_keys_under_input_cap_are_rejected_by_the_prefix_cap() -> None:
    """El ataque escalado, a defaults reales: rechazado POR EL CAP DE PREFIJO.

    Claves lo más grandes posible × 100 niveles de profundidad, sin exceder
    `json_max_input_bytes` (dimensionado dinámicamente contra el cap
    ENVIADO, no un tamaño de clave fijo — un cap de input más chico corre el
    riesgo de que un tamaño de clave fijo empuje el fixture por encima del
    cap y lo ataje el pre-parseo en vez del cap de prefijo). Con UNA sola
    hoja al fondo: `json_max_leaves` no puede verlo (hay 1 hoja) y
    `json_max_output_bytes` tampoco (la salida es ≤ el input por
    construcción).
    """
    raw = json_attack_corpus.deep_nested_large_keys_at_most(
        depth=json_attack_corpus.DEPTH_100, max_bytes=_CAP
    )

    assert len(raw) <= _CAP, (
        "el fixture DEBE quedar bajo json_max_input_bytes; si lo excede, lo "
        "ataja el pre-parseo y el test pasa sin ejercitar el cap de prefijo"
    )

    with pytest.raises(ParseError, match="json_max_prefix_bytes"):
        JSONParser().parse(raw)


def test_many_leaves_under_input_cap_are_rejected_by_the_leaf_cap() -> None:
    """El cap de hojas con su valor ENVIADO (500.000), no con uno encogido.

    600.000 escalares en un array: 1.2 MB de input, muy por debajo del cap de
    pre-parseo, y una salida de ~5 MB que no alcanza `json_max_output_bytes`.
    El único cap que puede atajarlo es el de hojas.
    """
    raw = b"[" + b"0," * 600_000 + b"0]"

    assert len(raw) <= _CAP, "el fixture debe quedar bajo json_max_input_bytes"

    with pytest.raises(ParseError, match="json_max_leaves"):
        JSONParser().parse(raw)


def test_output_at_defaults_is_rejected_specifically_by_the_output_cap() -> None:
    """Review Unit 4, RELI-002: `json_max_output_bytes` was the ONLY one of
    the four caps tested EXCLUSIVELY at a shrunk value
    (`JSON_MAX_OUTPUT_BYTES=5`, see the test above) — the identical defect
    pattern verify called CRITICAL-2 for the leaf cap, whose correction
    closed leaves and the prefix cap but left output untested at its real
    shipped value.

    `{"<4 MiB key>": {"0":0,"1":0,"2":0,"3":0,"4":0}}` — raw ~4 MB (well
    under `json_max_input_bytes`), 5 leaves (far under 500,000), depth 2.
    Every sibling's `child_prefix` re-adds the SAME ~4 MB outer-key length
    (design.md D2: the prefix charge is cumulative across every edge ever
    visited), so by the last sibling the cumulative prefix total is still
    well under `json_max_prefix_bytes` (33,554,432) — but the cumulative
    RENDERED OUTPUT (each line re-prints the same ~4 MB key as its prefix)
    crosses `json_max_output_bytes` (16,777,216) first. Only
    `json_max_output_bytes` can reject this shape at shipped defaults —
    verified: leaves (5) and prefix bytes stay under their own caps the
    whole way through.
    """
    key = "k" * 4_000_000
    raw = ('{"' + key + '": {' + ",".join(f'"{i}":0' for i in range(5)) + "}}").encode()

    assert len(raw) <= _CAP, "el fixture debe quedar bajo json_max_input_bytes"

    with pytest.raises(ParseError, match="json_max_output_bytes"):
        JSONParser().parse(raw)


def test_escaped_lone_surrogate_raises_parse_error_not_unicode_encode_error() -> None:
    r"""El guard de `UnicodeEncodeError`, con la ÚNICA forma que lo alcanza.

    Hallazgo del validador de fix-delta. Los tres tests que decían cubrir este
    guard alimentan bytes CRUDOS (`\xed\xa0\x80`), y el decode UTF-8 estricto que
    agregó la MISMA transacción de corrección (fix de `RISK-003`) los ataja antes:
    fallan con "JSON bytes are not valid UTF-8", sin llegar nunca al guard.

    Dos arreglos correctos por separado cuya interacción dejó un invariante sin
    pin: borrar el `except UnicodeEncodeError` dejaba la suite entera en verde.

    La forma escapada sí llega, porque `json.loads` NO valida pares de surrogates:
    devuelve el `str` `"\ud800"`, que después no se puede codificar a UTF-8 al
    medir los bytes del key-path. El contrato del ABC `Parser` exige que ninguna
    excepción distinta de `ParseError` escape de `parse()`.
    """
    # Escapado, no crudo: así sobrevive al decode estricto y alcanza el guard.
    raw = rb'{"\ud800": 1}'

    with pytest.raises(ParseError, match="cannot encode"):
        JSONParser().parse(raw)


def test_escaped_lone_surrogate_in_a_value_also_raises_parse_error() -> None:
    r"""Misma garantía por el camino del VALOR, no sólo el de la clave.

    La codificación ocurre en dos lugares distintos — el largo del key-path y el
    de la línea renderizada — así que un solo test dejaría la mitad sin cubrir.
    """
    raw = rb'{"a": "\ud800"}'

    with pytest.raises(ParseError, match="cannot encode"):
        JSONParser().parse(raw)
