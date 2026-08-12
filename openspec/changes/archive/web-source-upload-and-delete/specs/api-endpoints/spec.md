# Delta for api-endpoints

| Field | Value |
|---|---|
| Capability | `api-endpoints` |
| Base spec | `openspec/changes/bloque-3-api-ingesta/specs/api-endpoints/spec.md` |
| Change | `web-source-upload-and-delete` |
| Design ref | `design.md` (revision 2) — D3, D4, D5, D6, D7, D10, D12, D13 |
| PRD traceability | §4.1, §4.2 step 2, §11.3 |

## ADDED Requirements

### Requirement: multipart-upload-manual-source

`POST /projects/{project_id}/sources/upload` MUST accept a `multipart/form-data` body (`name`, `content_type`, `file`) for the `manual` source type, requiring `Action.WRITE`. Body size MUST be capped at `upload_max_bytes` (env-configurable, default 26,214,400 bytes), enforced by bounded reading of the request body — a declared `Content-Length` MUST NOT be trusted as authority over the bytes actually consumed. On success it MUST store the file, create the source (`status: "queued"`), enqueue ingestion, and return HTTP 201 `{source_id, job_id, status}`. `content_type` MUST be validated against the parser registry, never a hardcoded list.

#### Scenario: supported file type uploads and enqueues successfully

- GIVEN an analyst-authorized request with a PDF/DOCX/TXT part and a matching `content_type`
- WHEN `POST .../sources/upload` is called
- THEN the response is 201 with `source_id`, `job_id`, `status: "queued"`

#### Scenario: oversize body is rejected without buffering it whole

- GIVEN a body larger than `upload_max_bytes`, sent with a `Content-Length` that under-reports the true size
- WHEN the upload is submitted
- THEN the response is 413 before the full body is read or spooled to disk

#### Scenario: unsupported content_type is rejected against the registry

- GIVEN a `content_type` not present in the parser registry (e.g. `audio/mpeg`)
- WHEN the upload is submitted
- THEN the response is 415

#### Scenario: no auth returns 401, WRITE-insufficient role returns 403

- GIVEN a request without a token, or with a `viewer` role
- WHEN the upload is submitted
- THEN the response is 401 (no token) or 403 (viewer)

#### Scenario: storage failure leaves no partial source

- GIVEN the storage backend raises during upload
- WHEN the upload is submitted
- THEN no source row is created for that attempt

#### Scenario: enqueue failure after commit marks the source failed

- GIVEN storage succeeded and the source row committed, but enqueue then raises
- WHEN the upload completes
- THEN the source is marked `failed` and the response is 500

#### Scenario: the 4 JSON source types and JSON manual remain unaffected

- GIVEN `POST /projects/{project_id}/sources` with a JSON body for `google_drive`, `openproject`, `transcript`, `video`, or `manual`
- WHEN the request is submitted exactly as before this change
- THEN behavior is unchanged, including that a JSON `manual` source still predictably ends `failed` (knowingly retained, not addressed by this change)

---

### Requirement: uploaded-filename-sanitization

An uploaded file's name MUST be sanitized (Unicode NFD-normalized, diacritics stripped, unsafe characters replaced, path segments removed) before it is used anywhere. The sanitized name — never the raw browser-supplied name — MUST be the one embedded in the stored object's key AND the one that later appears in each resulting chunk's citation `source_url`.

#### Scenario: a real-world filename with diacritics, spaces, and parentheses is sanitized consistently

- GIVEN an uploaded file named `"3ksys - Moova - Documento BRD Técnico (BRD-DEV-006).pdf"`
- WHEN the source is created and later ingested
- THEN the sanitized name (no diacritics, no unsafe characters) appears both in the object's storage key and in the `source_url` of every resulting chunk citation

#### Scenario: a path-traversal filename is neutralized

- GIVEN an uploaded file whose declared name contains `../` or a directory separator
- WHEN the source is created
- THEN only the sanitized basename is used — no path segment escapes the source's own key prefix

---

### Requirement: delete-source-action-delete-tier

`DELETE /projects/{project_id}/sources/{source_id}` MUST require `Action.DELETE` (held only by `org_admin` and `project_manager`) — `Action.WRITE`-only roles (`analyst`, `qa`) MUST be refused. On success it soft-deletes the source row and its chunks, purges the OpenSearch documents and the raw S3 object for that source, and returns 204. Repeating the call on an already-deleted source MUST also return 204 and MUST re-run both purges (idempotent recovery path). A source id not visible to the caller's project MUST return 404. A purge failure occurring after the database commit MUST surface as a non-2xx error, never a silent 204.

#### Scenario: delete succeeds and purges every trace of the raw object

- GIVEN an existing source owned by the caller's project
- WHEN a project_manager or org_admin calls DELETE on it
- THEN the response is 204, the source's chunks are soft-deleted, its OpenSearch documents are gone, and zero raw S3 objects remain for that source

#### Scenario: repeat delete is idempotent and re-runs both purges

- GIVEN a source already soft-deleted
- WHEN DELETE is called again on the same id
- THEN the response is 204 again, the original `deleted_at` is preserved, and both purge operations run again

#### Scenario: unknown or foreign source returns 404

- GIVEN a source id that does not exist or belongs to another project
- WHEN DELETE is called
- THEN the response is 404

#### Scenario: a WRITE-only role is refused

- GIVEN a caller with only `Action.WRITE` (`analyst` or `qa`)
- WHEN DELETE is called
- THEN the response is 403

#### Scenario: a purge failure after commit surfaces as an error, not a silent success

- GIVEN the database soft-delete already committed, but the OpenSearch purge then raises
- WHEN the DELETE completes
- THEN the response is a 500-class error, not 204

---

### Requirement: supported-formats-endpoint

`GET /projects/{project_id}/sources/formats` MUST require `Action.READ` and return `200 {formats: [{content_type, label, extensions}], max_bytes}`. The `formats` list MUST be derived from the parser registry — it MUST NOT be hardcoded in this endpoint or duplicated from any other list, so adding a supported format elsewhere requires no change here.

#### Scenario: authenticated read returns the current registry-backed list

- GIVEN a caller with at least `Action.READ` on the project
- WHEN `GET .../sources/formats` is called
- THEN the response is 200 with one entry per currently supported registry format, plus `max_bytes`

#### Scenario: unauthenticated request is rejected

- GIVEN a request without a token
- WHEN `GET .../sources/formats` is called
- THEN the response is 401

---

### Requirement: list-sources-response-exposes-id

The response items of `GET /projects/{project_id}/sources` MUST include the source's unique identifier, so a specific row can be targeted for deletion.

#### Scenario: list item contains the source id

- GIVEN at least one source exists for the project
- WHEN `GET /projects/{project_id}/sources` is called
- THEN each item in the response includes an `id` matching the source's actual identifier
