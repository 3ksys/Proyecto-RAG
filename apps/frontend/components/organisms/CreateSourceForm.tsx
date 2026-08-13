/**
 * CreateSourceForm.tsx — Organism: source creation form.
 *
 * Integrates SourceTypeSelector + SourceConfigFields + name field.
 * Client-side validation mirrors the backend discriminated union (defensive).
 * Submit -> useCreateSource.mutate({project_id, name, config}) -> shows 201 queued result
 * for the 4 non-manual types; `manual` -> useUploadSource.mutate({..., file}) (FormData)
 * instead (design.md D5/D11 — manual is upload-only; the JSON manual path is a
 * knowingly retained, separate failing path this change does not touch).
 * DOES NOT poll /jobs.
 * Hidden entirely when useCan('WRITE') returns false (viewer RBAC).
 *
 * Design §5, §0 (AD-B6-4, AD-B6-5); web-source-upload-and-delete D5/D10/D11
 * Spec requirements: create-source-form-*, rbac-viewer-no-ve-el-form,
 *                    queued-status-renderizado-sin-polling, frontera-arquitectonica-*
 *
 * ARCHITECTURAL BOUNDARY:
 *   - MUST NOT import lib/api/client.ts directly
 *   - MUST NOT call the native fetch API directly
 *   - MUST NOT import lib/auth/* directly
 */

"use client";

import { useState } from "react";
import { SourceTypeSelector } from "@/components/atoms/SourceTypeSelector";
import { SourceConfigFields } from "@/components/molecules/SourceConfigFields";
import { DuplicateNameDialog } from "@/components/molecules/DuplicateNameDialog";
import { useCreateSource } from "@/lib/api/useCreateSource";
import { useUploadSource } from "@/lib/api/useUploadSource";
import { useSupportedFormats } from "@/lib/api/useSupportedFormats";
import { useSources } from "@/lib/api/useSources";
import { useCan } from "@/lib/auth/useCan";
import { useActiveProjectId } from "@/stores/projectStore";
import type { SourceType, SourceConfig, SupportedFormat, SourceSummary } from "@/types/api";

// ---------------------------------------------------------------------------
// Required fields per source type — mirrors backend discriminated union
//
// `manual` no longer requires a text `filename` (SEV-004/D11): the file
// itself is validated separately (see `validate()`'s file-presence check)
// because it lives in `selectedFile` state, not in `configValues`.
// ---------------------------------------------------------------------------

const REQUIRED_CONFIG_FIELDS: Record<SourceType, string[]> = {
  google_drive: ["folder_id"],
  openproject: ["project_identifier", "api_url"],
  transcript: ["meeting_id"],
  video: ["video_url"],
  manual: ["content_type"],
};

// ---------------------------------------------------------------------------
// Mutation error copy (RELI-001 + RESIL-101) — a pure function mapping the
// failed mutation's HTTP status to distinct, user-visible copy. Mirrors the
// SAME shape as DeleteConfirmDialog's errorMessageFor (status in, copy out)
// rather than inventing a second pattern. Unlike that dialog's helper, this
// one is TOTAL: every status (including null/unknown, e.g. a network
// failure with no HTTP response) resolves to a message — no failure path
// may render nothing (that silence was the CRITICAL defect this fixes).
// ---------------------------------------------------------------------------

function formatMaxBytesLabel(maxBytes: number | undefined): string {
  if (!maxBytes) return "el límite permitido";
  const mib = maxBytes / (1024 * 1024);
  const rounded = Number.isInteger(mib) ? mib : Math.round(mib * 10) / 10;
  return `${rounded} MiB`;
}

// ---------------------------------------------------------------------------
// SEV-UPLOAD-TIMEOUT-COMMITTAL (review correction, sources-debt-paydown) —
// design.md D5's exact non-committal string. An upload timeout does NOT mean
// the upload failed: the S3 object, the `sources` row and the enqueued
// ingestion job may already exist server-side (design.md D5). This copy must
// NEVER assert the opposite, and must be textContent-distinct from a
// confirmed server rejection (413/415/422/generic).
// ---------------------------------------------------------------------------

const UPLOAD_TIMEOUT_COPY =
  "La subida tardó demasiado y se canceló. Puede que el archivo se haya subido igual: revisá la lista de fuentes antes de volver a intentarlo.";

// ---------------------------------------------------------------------------
// Derived-field helpers (design.md D13/D14, sources-debt-paydown slice C1)
//
// Exported for direct unit testing — module-level pure helpers, matching how
// `submitErrorMessageFor` already lives in this component file.
// ---------------------------------------------------------------------------

/**
 * Derives a `content_type` from a selected `File`: match `file.type` against
 * the registry first, then fall back to matching the file's extension.
 * Returns `""` (never a default, never a guess) when neither matches — the
 * registry-bounded derivation can only ever produce a `content_type` the
 * formats endpoint already serves, so the frozen 3-MIME-type decision is
 * untouched and no type can be invented client-side (design.md D13).
 */
export function deriveContentType(file: File, formats: SupportedFormat[]): string {
  const byMimeType = formats.find((f) => f.content_type === file.type);
  if (byMimeType) return byMimeType.content_type;

  const lastDot = file.name.lastIndexOf(".");
  if (lastDot > 0) {
    const extension = file.name.slice(lastDot).toLowerCase();
    const byExtension = formats.find((f) => f.extensions.includes(extension));
    if (byExtension) return byExtension.content_type;
  }

  return "";
}

/**
 * Derives a display name from a filename: strips only the LAST extension,
 * preserving everything else — diacritics included (design.md D14).
 *
 * MUST NOT reuse or mirror the backend's `sanitize_filename`
 * (apps/backend/.../application/services/upload_policy.py:98). That
 * function NFD-normalizes and strips diacritics ON PURPOSE, because its
 * output must stay byte-identical to the worker's `canonical_key`
 * (invariant I-2 / SEV-002) — a security-relevant storage key. This display
 * name is a different value with a different purpose (what the user SEES),
 * and the user expects the accents to survive. Do not "unify" these two.
 */
export function deriveDisplayName(filename: string): string {
  const lastDot = filename.lastIndexOf(".");
  // No dot at all, or the dot is the filename's first character (dotfiles
  // like ".gitignore") — nothing safe to strip.
  if (lastDot <= 0) return filename;
  return filename.slice(0, lastDot);
}

// ---------------------------------------------------------------------------
// Client precheck against the useSources cache (source-duplicate-detection,
// task 3.8, spec precheck-cliente-no-autoritativo-via-cache-de-usesources).
//
// NON-AUTHORITATIVE: `useSources` (`["sources", projectId]`) has a 5-minute
// staleTime, so a "no match" here proves nothing — it only saves a round
// trip in the common case.
//
// NORMALIZATION PARITY WITH THE BACKEND (SEV-NORMALIZATION-DIVERGENCE — this
// comment used to claim the two "never disagree", which was false and actively
// suppressed the discovery of its own falsehood). The backend compares
// `lower(btrim(name, <explicit whitespace set>))` on both sides
// (`source_repository.py`'s `_FIND_ACTIVE_BY_NAME_SQL`). That set is passed
// EXPLICITLY precisely so it matches `String.prototype.trim()` below: bare
// `btrim(x)` strips ASCII spaces only, so a name like `"Informe\t"` used to
// match HERE and not on the server — and since a local match returns before
// either mutation fires (see the early return in the submit handler), no round
// trip ever corrected it. The user was blocked from creating a name the server
// would have accepted, with no way to find out why.
//
// FIXD-2: that set covers the UNICODE space separators too, not only ASCII.
// An earlier version of this comment claimed "whitespace parity is exact" while
// the backend set was ASCII-only (`" \t\r\n\v\f"`), which was FALSE: `trim()`
// below also strips U+00A0 NBSP, U+1680, U+2000..U+200A, U+2028/29, U+202F,
// U+205F and U+3000, and an ASCII-only `btrim` strips NONE of them — so
// `"Informe\u00A0"` matched here and not on the server. NBSP is a routine
// Word/Excel/web paste artifact, so this was the same live user-facing block as
// the tab case, not a theoretical one. The backend set now covers all of them.
//
// WHAT IS STILL NOT GUARANTEED, precisely:
//   1. U+FEFF: `trim()` strips it, but the backend set deliberately EXCLUDES it
//      because Python's `str.strip()` (used by the server's suggested-name
//      builder) does not strip it either — see `source_repository.py`'s
//      `_TRIM_CHARS` comment. So a name padded with U+FEFF may match HERE and
//      not on the server: this pre-check can FALSE-POSITIVE on a name the
//      server would accept.
//   2. `toLowerCase()` is Unicode full case mapping while SQL `lower()` is
//      collation/ICU-dependent, so the two can disagree on exotic code points
//      (they agree for ASCII and ordinary accented Latin text).
// Both are KNOWN, BOUNDED divergences. If either bites, the fix is to drop this
// pre-check for the affected input, NOT to add a second normalization here.
// ---------------------------------------------------------------------------

function findCachedDuplicate(
  attemptedName: string,
  cachedSources: SourceSummary[] | undefined
): SourceSummary | undefined {
  if (!cachedSources || cachedSources.length === 0) return undefined;
  const needle = attemptedName.trim().toLowerCase();
  return cachedSources.find((s) => s.name.trim().toLowerCase() === needle);
}

// source-duplicate-detection (design.md D3): the SAME stable `type` URI the
// backend's dedicated 409 handler returns (api/error_handlers.py). The
// discriminant is `type`, NEVER the bare 409 status — DELETE already uses
// 409 for an unrelated lock-timeout conflict (design.md D3's own note).
//
// Commit C (task 3.3) REMOVES the Commit B / task 2.10 interim copy branch
// from `submitErrorMessageFor` — a duplicate-name 409 now opens
// `DuplicateNameDialog` INSTEAD of the generic banner (see
// `isDuplicateConflict` below and its use in the JSX), so `errorType` is no
// longer a parameter of this function at all.
const DUPLICATE_SOURCE_NAME_PROBLEM_TYPE =
  "https://mobeats.io/problems/duplicate-source-name";

// source-duplicate-detection (design.md D7 correction, task 6.3): the
// stale-overwrite-conflict contract. A DIFFERENT `type` from the ordinary
// duplicate conflict above — raised uniformly for all four D7 fail-closed
// checks (unparseable id, no active row matching the name, wrong
// `source_type`, id not matching the row that now owns the name) so the
// response can never be an oracle for which check tripped. It means "the
// thing you tried to overwrite is no longer what you saw" — this is NOT a
// fresh duplicate decision point (there is nothing left to offer: the
// target is gone or changed), so it renders as a banner via
// `submitErrorMessageFor`, never `DuplicateNameDialog`.
const STALE_OVERWRITE_CONFLICT_PROBLEM_TYPE =
  "https://mobeats.io/problems/duplicate-source-conflict-stale";

const STALE_OVERWRITE_CONFLICT_COPY =
  "La fuente que intentabas sobrescribir ya no está disponible o cambió de estado. Actualizá la lista de fuentes e intentá de nuevo.";

function submitErrorMessageFor(
  status: number | null | undefined,
  maxBytes: number | undefined,
  isTimeout: boolean,
  isStaleOverwriteConflict = false
): string {
  // Highest precedence — mirrors DeleteConfirmDialog's errorMessageFor, which
  // also checks `isTimeout` before any status branch. A timeout is NEVER a
  // confirmed rejection, so it must never fall through to committal copy.
  // This precedence MUST survive the duplicate-conflict wiring below: a
  // duplicate 409 is a CONFIRMED server response, a timeout is an UNKNOWN
  // outcome, and `isDuplicateConflict` (below) is itself gated on
  // `!activeIsTimeout` so the two can never both claim the same render.
  if (isTimeout) {
    return UPLOAD_TIMEOUT_COPY;
  }
  // Second precedence, still above every generic status branch: a stale
  // overwrite conflict is a CONFIRMED 409, but it must never be confused
  // with the ordinary duplicate-name conflict (which opens a dialog, not
  // this banner) nor with a generic 409-shaped failure.
  if (isStaleOverwriteConflict) {
    return STALE_OVERWRITE_CONFLICT_COPY;
  }
  if (status === 413) {
    return `El archivo supera el tamaño máximo permitido (${formatMaxBytesLabel(maxBytes)}). Elegí un archivo más chico y volvé a intentar.`;
  }
  if (status === 415) {
    return "El tipo de contenido del archivo no está soportado. Elegí otro archivo o tipo.";
  }
  if (status === 422 || status === 400) {
    return "La solicitud no es válida. Revisá los datos ingresados e intentá de nuevo.";
  }
  if (status === 403 || status === 401) {
    return "No tenés permisos para realizar esta acción.";
  }
  return "No se pudo crear la fuente. Intentá de nuevo más tarde.";
}

// ---------------------------------------------------------------------------
// CreateSourceForm
// ---------------------------------------------------------------------------

export function CreateSourceForm() {
  const activeProjectId = useActiveProjectId();
  const canWrite = useCan("WRITE", activeProjectId ?? "");
  const { mutate, isPending, isSuccess, isError, error, data, reset } = useCreateSource();
  const {
    mutate: uploadMutate,
    isPending: uploadIsPending,
    isSuccess: uploadIsSuccess,
    isError: uploadIsError,
    error: uploadError,
    data: uploadData,
    reset: uploadReset,
  } = useUploadSource();
  const { data: formatsData, isLoading: formatsIsLoading, isError: formatsIsError } =
    useSupportedFormats(activeProjectId);
  // Non-authoritative client precheck (task 3.8) — read-only, never a
  // network call this component triggers itself (useSources already runs
  // elsewhere, e.g. SourcesPanel; this just reads its shared cache entry).
  const { data: cachedSources } = useSources(activeProjectId);

  const [name, setName] = useState("");
  const [sourceType, setSourceType] = useState<SourceType>("google_drive");
  const [configValues, setConfigValues] = useState<Record<string, string>>({});
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [fileInputResetKey, setFileInputResetKey] = useState(0);
  // source-duplicate-detection (task 3.5/3.8) — set ONLY by the client
  // precheck (a cache hit found BEFORE any mutation is attempted). The
  // server-driven conflict below needs no state of its own: it is derived
  // directly from the active mutation's own reactive error each render.
  const [precheckConflict, setPrecheckConflict] = useState<{
    attemptedName: string;
    existingSourceType: string | null;
  } | null>(null);

  const isManual = sourceType === "manual";
  const activeIsPending = isManual ? uploadIsPending : isPending;
  const activeIsSuccess = isManual ? uploadIsSuccess : isSuccess;
  const activeData = isManual ? uploadData : data;
  const activeIsError = isManual ? uploadIsError : isError;
  // Read `.status` without importing lib/api/client.ts's ApiError class
  // directly — components MUST NOT import that module, INCLUDING type-only
  // imports (see SourcesPanel.tsx for the exact boundary-test constraint
  // that forces this cast). The shape is the same either way.
  const activeErrorStatus = activeIsError
    ? (((isManual ? uploadError : error) as { status?: number } | null)?.status ?? null)
    : null;
  // Same structural cast, reading `.type` — the RFC 7807 discriminant
  // (design.md D3) `ApiError` already carries even without importing
  // `lib/api/client.ts` (components MUST NOT import that module, same
  // boundary constraint as `.status` above).
  const activeErrorType = activeIsError
    ? (((isManual ? uploadError : error) as { type?: string } | null)?.type ?? null)
    : null;
  // Read the `timeout` marker via the SAME established structural cast
  // SourcesPanel.tsx uses for the delete mutation (design.md D3) — do NOT
  // import ApiTimeoutError or `isTimeoutError` from lib/api/client.ts here,
  // even as a type-only import; the boundary check is a regex over import
  // lines. Scoped to `uploadError` deliberately: the spec requirement
  // (`upload-timeout-surfaces-distinct-non-committal-copy`) is manual-upload
  // only (design.md D5) — the JSON create path is untouched by this fix, and
  // `uploadError` is `null` whenever the active mutation is the create one.
  const activeIsTimeout = (uploadError as { timeout?: boolean } | null)?.timeout === true;
  // Same structural cast, reading `.problem` (design.md D4, `ApiError`'s
  // additive 5th constructor param) — the RFC 7807 extension members a
  // duplicate-name 409 carries (`existing_source_id`, `existing_source_type`,
  // `overwrite_available`, `suggested_name`).
  const activeErrorProblem = activeIsError
    ? (((isManual ? uploadError : error) as { problem?: Record<string, unknown> } | null)
        ?.problem ?? null)
    : null;

  // A duplicate-name conflict is a CONFIRMED server response, never a
  // timeout — `!activeIsTimeout` is redundant in practice (ApiTimeoutError
  // has no `.type` at all, so `activeErrorType` would already be `null`),
  // but is kept EXPLICIT so the timeout branch's highest-precedence
  // guarantee in `submitErrorMessageFor` can never be undermined here by a
  // future change to either check (see that function's comment).
  const isServerDuplicateConflict =
    activeIsError && !activeIsTimeout && activeErrorType === DUPLICATE_SOURCE_NAME_PROBLEM_TYPE;

  // source-duplicate-detection (design.md D7 correction, task 6.3) — a
  // DIFFERENT decision point from the ordinary duplicate conflict above: the
  // overwrite target changed or is gone. Never a timeout (same explicit
  // `!activeIsTimeout` discipline as `isServerDuplicateConflict`, so the
  // timeout branch's highest precedence in `submitErrorMessageFor` can never
  // be undermined here either) and mutually exclusive with it by construction
  // (the two `type` URIs are distinct strings, so both branches can never be
  // true for the same response).
  const isStaleOverwriteConflict =
    activeIsError &&
    !activeIsTimeout &&
    activeErrorType === STALE_OVERWRITE_CONFLICT_PROBLEM_TYPE;

  // Unifies the two triggers (server 409 / client precheck) into ONE shape
  // for `DuplicateNameDialog` — the server is authoritative and wins
  // whenever both happen to be present (spec:
  // "un 409 real del servidor MUST abrir el mismo diálogo incluso si el
  // pre-chequeo local no detectó nada").
  const duplicateDialogData = isServerDuplicateConflict
    ? {
        attemptedName: name.trim(),
        existingSourceType:
          (activeErrorProblem?.["existing_source_type"] as string | undefined) ?? null,
        suggestedName:
          (activeErrorProblem?.["suggested_name"] as string | null | undefined) ?? null,
        canOverwrite: (activeErrorProblem?.["overwrite_available"] as boolean | undefined) ?? false,
      }
    : precheckConflict
      ? {
          attemptedName: precheckConflict.attemptedName,
          existingSourceType: precheckConflict.existingSourceType,
          // The precheck is non-authoritative (task 3.8): it cannot compute
          // a suggested free name (only the server's bounded search, design.md
          // D5, can) and MUST NOT claim overwrite is possible on stale local
          // data alone — both actions stay hidden until a real 409 arrives.
          suggestedName: null,
          canOverwrite: false,
        }
      : null;
  const duplicateDialogOpen = duplicateDialogData !== null;

  // No project selected yet — prompt the user to select one first
  if (!activeProjectId) {
    return (
      <p className="text-sm text-gray-500 italic">
        Seleccioná un proyecto para continuar.
      </p>
    );
  }

  // RBAC: viewer cannot see the form at all (only shown when a project IS selected)
  if (!canWrite) {
    return (
      <p className="text-sm text-gray-500">
        No tenés permisos para crear fuentes en este proyecto.
      </p>
    );
  }

  function validate(): boolean {
    const newErrors: Record<string, string> = {};

    if (!name.trim()) {
      newErrors["name"] = "name es requerido / name is required";
    }

    for (const field of REQUIRED_CONFIG_FIELDS[sourceType]) {
      if (!configValues[field]?.trim()) {
        newErrors[field] = `${field} es requerido / ${field} is required`;
      }
    }

    // manual: the file lives in separate state (`selectedFile`), not in
    // `configValues` — validated here instead of via REQUIRED_CONFIG_FIELDS
    // (SEV-004/D11).
    if (sourceType === "manual" && !selectedFile) {
      newErrors["file"] = "El archivo es requerido / file is required";
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  }

  function buildConfig(): SourceConfig {
    switch (sourceType) {
      case "google_drive":
        return { type: "google_drive", folder_id: configValues["folder_id"] ?? "" };
      case "openproject":
        return {
          type: "openproject",
          project_identifier: configValues["project_identifier"] ?? "",
          api_url: configValues["api_url"] ?? "",
        };
      case "transcript":
        return { type: "transcript", meeting_id: configValues["meeting_id"] ?? "" };
      case "video":
        return { type: "video", video_url: configValues["video_url"] ?? "" };
      case "manual":
        // Unreachable on the upload path (handleSubmit routes "manual" to
        // useUploadSource before buildConfig() is ever called for it) — kept
        // only so this switch stays exhaustive over SourceType (design.md D11).
        return {
          type: "manual",
          filename: configValues["filename"] ?? "",
          content_type: configValues["content_type"] ?? "",
        };
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (!validate()) return;

    // Non-authoritative client precheck (task 3.8) — BEFORE calling either
    // mutation. A cache hit skips the round trip in the common case; a MISS
    // proves nothing (the cache can be up to 5 minutes stale) and simply
    // falls through to the real submit, where the server's own 409 remains
    // the only authority.
    const trimmedName = name.trim();
    const cachedMatch = findCachedDuplicate(trimmedName, cachedSources);
    if (cachedMatch) {
      setPrecheckConflict({
        attemptedName: trimmedName,
        existingSourceType: cachedMatch.type,
      });
      return;
    }

    if (sourceType === "manual") {
      if (!selectedFile) return; // validate() already guards this; defensive only
      uploadMutate(
        {
          project_id: activeProjectId ?? "",
          name: name.trim(),
          content_type: configValues["content_type"] ?? "",
          file: selectedFile,
        },
        {
          onSuccess: () => {
            setName("");
            setConfigValues({});
            setSelectedFile(null);
            setErrors({});
            // RESIL-105: the native <input type="file"> is uncontrolled, so
            // clearing `selectedFile` state alone leaves the browser still
            // displaying the previous filename. Bump the reset key to force
            // SourceConfigFields (and its file input) to remount.
            setFileInputResetKey((k) => k + 1);
          },
        }
      );
      return;
    }

    const config = buildConfig();
    mutate(
      { project_id: activeProjectId ?? "", name: name.trim(), config },
      {
        onSuccess: () => {
          // Reset form on success
          setName("");
          setConfigValues({});
          setErrors({});
        },
      }
    );
  }

  function handleConfigChange(partial: Partial<SourceConfig>) {
    setConfigValues((prev) => ({ ...prev, ...(partial as Record<string, string>) }));
  }

  function handleFileChange(file: File | null) {
    setSelectedFile(file);
    if (!file) return;

    // Clean state across submits (spec: create-source-form-clean-state-
    // across-submits, RELI-005 review correction): a NEW FILE SELECTION is
    // one of the three triggers — alongside a type change and a successful
    // submit — that must clear a stale banner from a PREVIOUS attempt. This
    // handler is wired ONLY to the manual file input, so only the upload
    // mutation's banner is in play here (same reasoning as handleTypeChange,
    // D11, which resets both).
    uploadReset();

    // Derive-or-empty on EVERY file-selection event (design.md D13): a
    // content_type derived for a previous file must never silently carry
    // over to a new one. The select stays a visible OVERRIDE the user can
    // still change — derivation just replaces guessing with a registry-
    // bounded default.
    const derivedContentType = deriveContentType(file, formatsData?.formats ?? []);
    setConfigValues((prev) => ({ ...prev, content_type: derivedContentType }));

    // Fill `name` only when it is still empty (design.md D14) — a typed
    // name is authored content and is NEVER overwritten by a later file
    // selection.
    if (!name.trim()) {
      setName(deriveDisplayName(file.name));
    }
  }

  function handleTypeChange(type: SourceType) {
    setSourceType(type);
    setConfigValues({});
    setSelectedFile(null);
    setErrors({});
    // FCD-2 (design.md D11): `reset()` clears BOTH `isError` and
    // `isSuccess`, so neither a stale error banner NOR a stale success
    // banner (carrying a PREVIOUS submit's source_id) survives a type
    // change. Both mutations are reset regardless of which one is active.
    reset();
    uploadReset();
  }

  // Dismissing the dialog (Cancelar / overlay / Escape / header X) must
  // clear BOTH possible triggers: the local precheck flag, and — when the
  // dialog is server-driven — the mutation's own error state (mirrors
  // handleTypeChange's "reset both mutations regardless of which is
  // active" discipline just above).
  function handleDuplicateDialogOpenChange(open: boolean) {
    if (open) return;
    setPrecheckConflict(null);
    if (isManual) {
      uploadReset();
    } else {
      reset();
    }
  }

  // Task 6.3 (D2) — confirming "Sobrescribir" resubmits the SAME attempted
  // name (never the suggested suffix — the user chose to replace the
  // existing row, not create a new one) with `overwrite_source_id` set to
  // the conflicting row's id, so `useUploadSource` (task 6.1) appends the
  // extra FormData part the router now honors (design.md D7/D8, `bf1e006`/
  // `b3ada14`). Only reachable for `manual` uploads in practice — overwrite
  // is multipart-only (design.md D6) and `DuplicateNameDialog` only renders
  // this action when the server's `overwrite_available` was `true`, which
  // only ever happens for a manual→manual multipart conflict — but this
  // function does not special-case that: `duplicateDialogData` is always
  // server-driven whenever `canOverwrite` could have been `true`, so
  // `isServerDuplicateConflict` (and therefore `isManual`, given design.md
  // D6) already guarantees the branch below is the one that runs.
  function handleConfirmOverwrite() {
    const existingSourceId = activeErrorProblem?.["existing_source_id"] as
      | string
      | undefined;
    if (!existingSourceId) return; // defensive only — the button is hidden otherwise
    if (!selectedFile) return; // defensive only — file already required to reach this dialog

    const attemptedName = duplicateDialogData?.attemptedName ?? name.trim();

    uploadReset();
    uploadMutate(
      {
        project_id: activeProjectId ?? "",
        name: attemptedName,
        content_type: configValues["content_type"] ?? "",
        file: selectedFile,
        overwrite_source_id: existingSourceId,
      },
      {
        onSuccess: () => {
          setName("");
          setConfigValues({});
          setSelectedFile(null);
          setErrors({});
          setFileInputResetKey((k) => k + 1);
        },
      }
    );
  }

  function handleConfirmSuffix() {
    const suggested = duplicateDialogData?.suggestedName;
    if (!suggested) return; // defensive only — the button is hidden otherwise

    setPrecheckConflict(null);
    setName(suggested);

    if (isManual) {
      uploadReset();
      if (!selectedFile) return; // defensive only — file already required to reach this dialog
      uploadMutate(
        {
          project_id: activeProjectId ?? "",
          name: suggested,
          content_type: configValues["content_type"] ?? "",
          file: selectedFile,
        },
        {
          onSuccess: () => {
            setName("");
            setConfigValues({});
            setSelectedFile(null);
            setErrors({});
            setFileInputResetKey((k) => k + 1);
          },
        }
      );
      return;
    }

    reset();
    const config = buildConfig();
    mutate(
      { project_id: activeProjectId ?? "", name: suggested, config },
      {
        onSuccess: () => {
          setName("");
          setConfigValues({});
          setErrors({});
        },
      }
    );
  }

  return (
    <div className="mx-auto max-w-lg">
      <h2 className="mb-4 text-lg font-semibold text-gray-900">Crear fuente</h2>

      {/* Success: show queued result WITHOUT polling */}
      {activeIsSuccess && activeData && (
        <div
          className="mb-4 rounded-md border border-green-200 bg-green-50 p-4"
          role="status"
        >
          <p className="text-sm font-medium text-green-800">
            Fuente creada correctamente
          </p>
          <p className="mt-1 text-sm text-green-700">
            ID: <span className="font-mono">{activeData.source_id}</span>
          </p>
          <p className="mt-1 text-sm text-green-700">
            Estado:{" "}
            <span className="font-mono font-medium">{activeData.status}</span>{" "}
            {activeData.status === "queued" && (
              <span className="text-xs text-green-600">(En cola)</span>
            )}
          </p>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4" data-testid="create-source-form">
        {/* Name field */}
        <div className="flex flex-col gap-1">
          <label htmlFor="source-name" className="text-sm font-medium text-gray-700">
            Nombre / Name
          </label>
          <input
            id="source-name"
            name="source-name"
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Nombre de la fuente"
            aria-label="Name"
            className="block w-full rounded-md border border-input px-3 py-2 text-sm shadow-sm focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring"
          />
          {errors["name"] && (
            <p className="text-xs text-red-600" role="alert">
              {errors["name"]}
            </p>
          )}
        </div>

        {/* Source type selector */}
        <SourceTypeSelector value={sourceType} onTypeChange={handleTypeChange} />

        {/* Conditional config fields */}
        <SourceConfigFields
          key={fileInputResetKey}
          sourceType={sourceType}
          onChange={handleConfigChange}
          values={configValues}
          onFileChange={handleFileChange}
          selectedFileName={selectedFile?.name}
          formats={formatsData?.formats}
          formatsLoading={formatsIsLoading}
          formatsError={formatsIsError}
        />

        {/* Config field errors */}
        {REQUIRED_CONFIG_FIELDS[sourceType].map((field) =>
          errors[field] ? (
            <p key={field} className="text-xs text-red-600" role="alert">
              {errors[field]}
            </p>
          ) : null
        )}

        {/* manual: file-presence error (the file lives outside REQUIRED_CONFIG_FIELDS) */}
        {isManual && errors["file"] && (
          <p className="text-xs text-red-600" role="alert">
            {errors["file"]}
          </p>
        )}

        {/* Mutation error (RELI-001 + RESIL-101): every rejected submission
            — create OR upload — MUST render distinct, status-specific copy.
            The selected file/config values are intentionally left untouched
            so a retry is one click away. A duplicate-name 409 is handled
            by DuplicateNameDialog INSTEAD of this banner (task 3.3/3.5) —
            `!isServerDuplicateConflict` is what makes that "instead of",
            not "in addition to". A STALE overwrite conflict (task 6.3,
            design.md D7 correction) is a DIFFERENT `type` — it is NOT gated
            out here, so it renders through this same banner with its own
            distinct copy (see `submitErrorMessageFor`'s dedicated branch):
            there is no fresh decision point to offer via the dialog when the
            target itself is what changed. */}
        {activeIsError && !isServerDuplicateConflict && (
          <div
            className="rounded-md border border-danger/30 bg-danger/5 p-3"
            role="alert"
            data-testid="submit-error-message"
          >
            <p className="text-sm text-danger">
              {submitErrorMessageFor(
                activeErrorStatus,
                formatsData?.max_bytes,
                activeIsTimeout,
                isStaleOverwriteConflict
              )}
            </p>
          </div>
        )}

        {/* Submit button */}
        <button
          type="submit"
          disabled={activeIsPending}
          aria-busy={activeIsPending}
          data-testid="add-source-btn"
          className="w-full rounded-md bg-cta px-4 py-2 text-sm font-medium text-cta-foreground shadow-sm hover:bg-cta-hover focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60 disabled:cursor-not-allowed"
        >
          {activeIsPending ? "Cargando..." : "Crear fuente"}
        </button>
      </form>

      {/* source-duplicate-detection (task 3.5) — the decision point for a
          duplicate-name conflict, from either the server's 409 or the
          client precheck above. CreateSourceForm owns this state exclusively
          (design.md "Frontend" contract) and is the only caller of both
          possible resubmits. */}
      {duplicateDialogOpen && duplicateDialogData && (
        <DuplicateNameDialog
          open={duplicateDialogOpen}
          attemptedName={duplicateDialogData.attemptedName}
          existingSourceType={duplicateDialogData.existingSourceType}
          suggestedName={duplicateDialogData.suggestedName}
          canOverwrite={duplicateDialogData.canOverwrite}
          onOverwrite={handleConfirmOverwrite}
          onSaveAsNewVersion={handleConfirmSuffix}
          onOpenChange={handleDuplicateDialogOpenChange}
          isPending={activeIsPending}
        />
      )}
    </div>
  );
}
