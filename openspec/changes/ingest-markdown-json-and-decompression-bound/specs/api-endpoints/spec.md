# Delta for api-endpoints

| Field | Value |
|---|---|
| Capability | `api-endpoints` |
| Base spec | `openspec/specs/api-endpoints/spec.md` |
| Change | `ingest-markdown-json-and-decompression-bound` |
| Proposal ref | Scope item 1, 5 (markdown only); Affected Areas table |

> **Scope update (2026-08-14)**: `application/json` acceptance was REMOVED from
> this delta — JSON ingestion was descoped after a bounded review escalate (see
> `proposal.md`'s "Scope update" note and `reviews/verify.md`). The
> `application/json` requirement text and scenario now live in
> `openspec/changes/ingest-json-source-type/`.

Neither `multipart-upload-manual-source` nor `supported-formats-endpoint` needs its normative
text changed: both already say the accepted/listed content types are whatever the parser registry
currently contains, never a hardcoded list. Registering `text/markdown` in that registry
(`text-parsers` delta, this same change) is therefore new *behavior* without any change to
existing requirement wording — per the ADDED-vs-MODIFIED rule, this is `ADDED`.

## ADDED Requirements

### Requirement: markdown-uploads-accepted

Once `text/markdown` is registered in the parser registry, `POST
/projects/{project_id}/sources/upload` MUST accept it like any other registered content type
(previously returned 415), and `GET /projects/{project_id}/sources/formats` MUST list it with its
label and extension — with zero code changes to either endpoint, per the existing registry-driven
requirements.

#### Scenario: a markdown upload is now accepted instead of rejected

- GIVEN an analyst-authorized request with a `.md` file and `content_type: text/markdown`
- WHEN `POST .../sources/upload` is called
- THEN the response is 201 with `source_id`, `job_id`, `status: "queued"` (previously 415)

#### Scenario: /formats lists the new entry

- GIVEN a caller with at least `Action.READ` on the project
- WHEN `GET .../sources/formats` is called
- THEN the response includes an entry for `text/markdown`, with a label and extensions
