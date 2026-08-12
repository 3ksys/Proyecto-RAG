# Delta for text-parsers

| Field | Value |
|---|---|
| Capability | `text-parsers` |
| Base spec | `openspec/changes/bloque-3-api-ingesta/specs/text-parsers/spec.md` |
| Change | `web-source-upload-and-delete` |
| Design ref | `design.md` — corrections table, D3, "Named authorities" |

## ADDED Requirements

### Requirement: registry-enumeration-is-the-single-source-of-truth

`ParserFactory` MUST expose a `list_supported_types()` enumeration derived from its own format registry, and the "unsupported format" error's message MUST be built from that same registry rather than a hardcoded list of MIME types. This enumeration MUST be the sole authority the formats endpoint and the upload endpoint's 415 check rely on — no other list of supported formats MUST exist anywhere else in the codebase.

#### Scenario: enumeration reflects exactly the registered formats

- GIVEN the current parser registry
- WHEN `list_supported_types()` is called
- THEN it returns exactly the registry's keys, sorted, with no omissions or additions

#### Scenario: the unsupported-format error message matches the registry, not a hardcoded list

- GIVEN an unsupported `content_type`
- WHEN a parser lookup fails
- THEN the raised error's message lists exactly the registry's current keys
