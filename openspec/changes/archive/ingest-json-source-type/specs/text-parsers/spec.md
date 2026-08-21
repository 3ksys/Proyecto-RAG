# Delta for text-parsers

## ADDED Requirements

### Requirement: json-parser

`JSONParser` MUST flatten well-formed JSON into one `key.path: value` line per
leaf: dot-separated key paths, dot-indexed arrays (`items.0.sku`, never
bracket-indexed), no escaping — `{"a.b": 1}` and `{"a": {"b": 1}}` both render
`a.b: 1`, an accepted, tested ambiguity, not a defect. Booleans MUST render as
the JSON literals `true`/`false` (never Python's `True`/`False`), with the
`bool` check performed BEFORE any numeric branch (`bool` is a subclass of
`int` in Python). A root `null`, `{}`, or `[]` (no addressable leaves) MUST
flatten to `""`, landing on the existing `no_text_extracted` classification. A
`null` LEAF inside a structure (e.g. `{"status": null}`) MUST still emit its
line. Nesting depth MUST be checked against the configured `json_max_depth`
on entry to a container, before descending into its children, and MUST raise
`ParseError` on the first container past that depth — never truncate.
`parse()` MUST wrap `json.JSONDecodeError`, `UnicodeDecodeError`,
`RecursionError`, and `ValueError` into `ParseError` — the last one covers
CPython 3.12's int-string-digit-limit (`sys.set_int_max_str_digits`), which
`json.loads` can raise as a bare `ValueError` for an oversized integer
literal. No exception type other than `ParseError` MUST escape `parse()`, per
the `Parser` ABC contract (`base.py`).

#### Scenario: booleans render as JSON literals, not Python repr

- GIVEN `{"active": true, "flag": false}`
- WHEN `JSONParser.parse()` runs
- THEN the output contains `active: true` and `flag: false`, never `True`/`False`

#### Scenario: key-path collision renders identically without escaping

- GIVEN two separate documents, `{"a.b": 1}` and `{"a": {"b": 1}}`
- WHEN each is parsed independently
- THEN both produce the identical line `a.b: 1`

#### Scenario: root null, empty object, and empty array all yield no text extracted

- GIVEN a JSON document whose root is `null`, `{}`, or `[]`
- WHEN it is parsed and ingested
- THEN the flattened text is `""` and the source ends in the existing
  `no_text_extracted` failure path

#### Scenario: an internal null leaf still emits its line

- GIVEN `{"status": null}`
- WHEN it is parsed
- THEN the output contains the line `status: null`

#### Scenario: nesting past the configured depth is a hard reject

- GIVEN a JSON document nested one level past `json_max_depth`
- WHEN it is parsed
- THEN `ParseError` is raised before any deeper descent is attempted

#### Scenario: an oversized integer literal raises ParseError, not a bare ValueError

- GIVEN a JSON document containing an integer literal built from 5,000 digits
  (`b"9" * 5000`), which makes `json.loads` raise a bare `ValueError` under
  CPython 3.12's int-string-digit limit
- WHEN `JSONParser.parse()` is called on it
- THEN `ParseError` is raised — no bare `ValueError` escapes `parse()`

### Requirement: json-format-registration

`_REGISTRY` and `_FORMAT_META` MUST gain an `application/json` entry in the
same commit that removes the `test_application_json_is_not_registered`
tripwire test — never in a separate commit, and never with the tripwire
removed first. This keeps `list_supported_types()` and the `/formats`
endpoint (`supported-formats-endpoint`, capability `api-endpoints`) correct
by construction, with no source change required outside the registry itself.

#### Scenario: JSON registration and tripwire removal land atomically

- GIVEN the current parser registry without an `application/json` entry and
  the tripwire test asserting its absence
- WHEN the registry entry for `application/json` is added
- THEN `test_application_json_is_not_registered` is removed in that same
  commit, and `list_supported_types()` now includes `application/json`
