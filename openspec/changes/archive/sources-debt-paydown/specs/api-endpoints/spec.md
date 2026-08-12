# Delta for api-endpoints

| Field | Value |
|---|---|
| Capability | `api-endpoints` |
| Base spec | `openspec/changes/web-source-upload-and-delete/specs/api-endpoints/spec.md` |
| Change | `sources-debt-paydown` |
| Design ref | `design.md` — D7, D8 |

## ADDED Requirements

### Requirement: list-sources-response-exposes-failure-code

The response items of `GET /projects/{project_id}/sources` MUST include a failure classification for sources in status `failed`, drawn from a closed, predefined set of codes. A failure that does not match any known class MUST be reported under a generic fallback code within that same closed set — never as free text. The raw diagnostic string stored server-side, and any credential or configuration value stored alongside it, MUST NEVER appear anywhere in the response.

#### Scenario: a recognized failure exposes its mapped code

- GIVEN a source in status `failed` whose stored diagnostic matches a known failure class
- WHEN `GET /projects/{project_id}/sources` is called
- THEN the corresponding item carries the mapped code from the closed set

#### Scenario: an unrecognized failure exposes the generic fallback code, never the raw text

- GIVEN a source in status `failed` whose stored diagnostic matches no known class
- WHEN the list is requested
- THEN the item carries the generic fallback code, and the response body does not contain the raw diagnostic text

#### Scenario: a non-failed source carries no failure code

- GIVEN a source not in status `failed`
- WHEN the list is requested
- THEN the item's failure classification is absent or null

#### Scenario: a stored credential never reaches the response

- GIVEN a source whose stored configuration includes a credential alongside its diagnostic
- WHEN the list is requested
- THEN the credential value does not appear anywhere in the response body
