/**
 * NewAreaSourceModal.tsx — Organism: modal V2 de alta manual de fuente por
 * Área. PR6-D, unidad D.1 ("la más grande, y es SOLO frontend").
 *
 * Figma `2448:20195` (600×448). ADITIVO — no reemplaza `CreateSourceModal.tsx`
 * ni ninguno de los otros 3 conectores (`OPENPROJECT`, `TRANSCRIPT`, `VIDEO`):
 * ocho capabilities vivas los nombran normativamente
 * (`aggregate-query-guard`, `api-endpoints`, `chat-query`, `frontend-auth`,
 * `ingestion-pipeline`, `source-config-schema`, `source-duplicate-detection`,
 * `sources-management`), así que sacarlos crearía MUSTs colgados. Este
 * componente NO toca `SourceConfigFields.tsx` ni `SourceTypeSelector.tsx`.
 * `GOOGLE_DRIVE` se vincula por Área desde `AreaDetail.tsx`
 * (`PUT /areas/{area_id}/folders/{sensitivity}/link`), no acá.
 *
 * EL BACKEND NO CAMBIA
 * ----------------------
 * `POST /collections/{collection_id}/sources/upload` ya existe y ya lo consume
 * `useUploadSource`. Una "colección" ES la tupla (Área, sensibilidad) desde
 * PR1 — cada Área tiene sus 3 carpetas P/R/C, y `GET /areas/{area_id}`
 * (`useAreaDetail`) devuelve las 3 con su `id` (que ES el `collection_id`) y
 * su `sensitivity`. El selector "Área + Tipo de carpeta" resuelve a
 * EXACTAMENTE una colección, y de ahí sale el `collection_id` de la ruta de
 * upload (adr-040-rename-restante: antes este comentario decía `project_id`,
 * cuando el nombre de la ruta y el del campo de la mutación todavía diferían
 * del de la colección real; hoy los tres nombres coinciden) — este componente
 * compone `useAreas` + `useAreaDetail` + `useUploadSource`, no inventa ningún
 * endpoint nuevo.
 *
 * "TIPO DE CARPETA" — LOS 3 VALORES SON `LevelLabel` (D.2), NO TEXTO LIBRE
 * --------------------------------------------------------------------------
 * Un `<select>` nativo no puede pintar un ícono dentro de sus `<option>`
 * (limitación real del navegador, no una elección de estilo), así que las
 * OPCIONES son texto (`LEVEL_LABELS`), pero la fuente de esas 3 etiquetas es
 * el mismo átomo que usan `AreaFolderCard`/`ContentAccessMatrix` — nunca un
 * cuarto array hardcodeado.
 *
 * SOLO .CSV, Y EL TOPE DE TAMAÑO ES UNA DIVERGENCIA DECLARADA
 * --------------------------------------------------------------
 * El Figma dice "Máximo 5 MB", pero el backend real acepta hasta 6 MiB
 * (`apps/backend/.../api/settings.py:896`, `csv_max_upload_bytes =
 * 6_291_456`). Se valida en el cliente contra 5 MB (el número que el
 * copy MUESTRA), no contra el tope real del backend: así el copy nunca
 * miente sobre lo que este formulario acepta, y nunca se rechaza acá algo
 * que el backend hubiera aceptado bajo su propio tope más generoso —
 * la elección es estrictamente MÁS conservadora, nunca al revés. Reportado
 * como divergencia de brief, no corregido en silencio.
 *
 * PURELY CONTROLLED sobre su propio submit — mismo split que
 * `NewUserModal`/`NewPersonalProjectModal`: el propio componente compone los
 * 3 hooks read/write que necesita (a diferencia de esos dos, que reciben
 * `onCreate`/`onCreateUser` inyectado), porque acá no hay un caller de
 * página todavía apuntando este flujo — ver nota de apply-progress sobre el
 * punto de entrada.
 */

"use client";

import { useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { Check, ChevronDown } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { LEVEL_LABELS, type Sensitivity } from "@/components/atoms/LevelLabel";
import { useAreas } from "@/lib/api/useAreas";
import { useAreaDetail } from "@/lib/api/useAreaDetail";
import { useUploadSource } from "@/lib/api/useUploadSource";

const FOLDER_TYPE_ORDER: Sensitivity[] = ["publico_interno", "restringido", "confidencial"];

/** Ver docstring del módulo: conservador a propósito frente a los 6 MiB reales del backend. */
const MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024;

const CONTENT_TYPE = "text/csv";

// ---------------------------------------------------------------------------
// RESI-001 (review correction, SEV-UPLOAD-TIMEOUT-COMMITTAL) — same
// non-committal string CreateSourceForm.tsx already uses for the exact same
// hook. On a timeout the outcome is UNKNOWN (useUploadSource.ts:15-24): the
// file, the source row and the ingestion job may already exist server-side.
// This copy MUST NEVER invite a retry over an unknown result, and MUST stay
// textContent-distinct from the confirmed-rejection copy below.
// ---------------------------------------------------------------------------
const UPLOAD_TIMEOUT_COPY =
  "La subida tardó demasiado y se canceló. Puede que el archivo se haya subido igual: revisá la lista de fuentes antes de volver a intentarlo.";

const GENERIC_UPLOAD_FAILURE_COPY = "No se pudo cargar la fuente. Intentá de nuevo.";

export interface NewAreaSourceModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function validateFile(file: File): string | null {
  if (!file.name.toLowerCase().endsWith(".csv")) {
    return "Solo se aceptan archivos .csv.";
  }
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return "El archivo supera el máximo de 5 MB.";
  }
  return null;
}

export function NewAreaSourceModal({ open, onOpenChange }: NewAreaSourceModalProps) {
  const { data: areas } = useAreas();
  const [areaId, setAreaId] = useState("");
  const [sensitivity, setSensitivity] = useState<Sensitivity | "">("");
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const { data: areaDetail } = useAreaDetail(areaId);
  const uploadMutation = useUploadSource();
  const isPending = uploadMutation.isPending;

  const selectedFolder =
    areaDetail?.folders.find((folder) => folder.sensitivity === sensitivity) ?? null;

  const canSubmit =
    areaId !== "" &&
    sensitivity !== "" &&
    selectedFolder !== null &&
    file !== null &&
    fileError === null &&
    !isPending;

  function resetForm() {
    setAreaId("");
    setSensitivity("");
    setFile(null);
    setFileError(null);
    setSubmitError(null);
  }

  function handleAreaChange(e: ChangeEvent<HTMLSelectElement>) {
    setAreaId(e.target.value);
    // Un Nivel/carpeta de otra Área no debe sobrevivir al cambio de Área —
    // mismo principio que `MemberSubjectFields`'s `withArea`.
    setSensitivity("");
  }

  function applyFile(candidate: File | null) {
    if (candidate === null) {
      setFile(null);
      setFileError(null);
      return;
    }
    const problem = validateFile(candidate);
    setFile(problem === null ? candidate : null);
    setFileError(problem);
  }

  function handleFileInputChange(e: ChangeEvent<HTMLInputElement>) {
    applyFile(e.target.files?.[0] ?? null);
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    applyFile(e.dataTransfer.files?.[0] ?? null);
  }

  async function handleSubmit() {
    if (!canSubmit || selectedFolder === null || file === null) return;
    setSubmitError(null);
    try {
      await uploadMutation.mutateAsync({
        collection_id: selectedFolder.id,
        name: file.name,
        content_type: CONTENT_TYPE,
        file,
      });
      resetForm();
      onOpenChange(false);
    } catch (uploadError) {
      // RESI-001 (review correction) — a timeout is NEVER a confirmed
      // rejection (design.md D5/SEV-UPLOAD-TIMEOUT-COMMITTAL): the file may
      // already exist server-side, so inviting a retry here can produce a
      // double upload. Same structural cast CreateSourceForm.tsx uses for
      // the same hook — components MUST NOT import lib/api/client.ts
      // directly, INCLUDING type-only imports, so `ApiTimeoutError` is never
      // imported here; its `.timeout` marker is read structurally instead.
      const isTimeout =
        (uploadError as { timeout?: boolean } | null)?.timeout === true;
      // Every other rejection (413/415/422/network/generic) IS a confirmed
      // outcome — same generic-message idiom as `NewUserModal`/`AreaDetail`'s
      // own mutation handlers for statuses this flow does not yet map to
      // distinct copy.
      setSubmitError(isTimeout ? UPLOAD_TIMEOUT_COPY : GENERIC_UPLOAD_FAILURE_COPY);
    }
  }

  return (
    <FormModalShell
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) resetForm();
        onOpenChange(nextOpen);
      }}
      title="Nueva fuente"
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-col gap-1">
          <label htmlFor="new-area-source-area" className="text-sm font-medium text-foreground">
            Área *
          </label>
          <div className="relative flex items-center">
            <select
              id="new-area-source-area"
              value={areaId}
              disabled={isPending}
              onChange={handleAreaChange}
              className="block w-full appearance-none rounded-m3-xl border border-input bg-background px-3 py-2 pr-9 text-sm text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
            >
              <option value="">Seleccioná un Área</option>
              {(areas ?? []).map((area) => (
                <option key={area.id} value={area.id}>
                  {area.name}
                </option>
              ))}
            </select>
            <span className="pointer-events-none absolute right-3 flex items-center text-muted-foreground">
              <ChevronDown className="h-4 w-4" aria-hidden="true" />
            </span>
          </div>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="new-area-source-folder-type" className="text-sm font-medium text-foreground">
            Tipo de carpeta *
          </label>
          <div className="relative flex items-center">
            <select
              id="new-area-source-folder-type"
              value={sensitivity}
              disabled={isPending || areaId === ""}
              onChange={(e) => setSensitivity(e.target.value as Sensitivity)}
              className="block w-full appearance-none rounded-m3-xl border border-input bg-background px-3 py-2 pr-9 text-sm text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
            >
              <option value="">Seleccioná un tipo de carpeta</option>
              {FOLDER_TYPE_ORDER.map((key) => (
                <option key={key} value={key}>
                  {LEVEL_LABELS[key]}
                </option>
              ))}
            </select>
            <span className="pointer-events-none absolute right-3 flex items-center text-muted-foreground">
              <ChevronDown className="h-4 w-4" aria-hidden="true" />
            </span>
          </div>
        </div>

        <div
          role="button"
          tabIndex={0}
          onClick={() => fileInputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
          }}
          onDragOver={(e) => e.preventDefault()}
          onDrop={handleDrop}
          className="flex h-[124px] w-full flex-col items-center justify-center gap-1 rounded-lg border border-dashed border-input bg-background px-4 text-center"
        >
          <p className="text-sm font-medium text-foreground">Adjuntar archivo</p>
          <p className="text-xs text-muted-foreground">
            Arrastrá tu archivo acá o{" "}
            <span className="underline">seleccioná desde tu computadora</span>
          </p>
          <p className="text-xs text-muted-foreground">Solo archivos .csv · Máximo 5 MB</p>
          {file && (
            <p className="text-xs text-foreground">Archivo elegido: {file.name}</p>
          )}
          <input
            ref={fileInputRef}
            data-testid="new-area-source-modal-file-input"
            type="file"
            accept=".csv"
            onChange={handleFileInputChange}
            className="hidden"
          />
        </div>

        {fileError && (
          <p role="alert" className="text-xs text-destructive">
            {fileError}
          </p>
        )}

        {submitError && (
          <p role="alert" className="text-xs text-destructive">
            {submitError}
          </p>
        )}

        <div className="flex justify-end gap-[10px] pt-[14px]">
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            disabled={isPending}
            className="rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={handleSubmit}
            disabled={!canSubmit}
            aria-busy={isPending}
            className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Check className="h-5 w-5" aria-hidden="true" />
            {isPending ? "Cargando..." : "Crear fuente"}
          </button>
        </div>
      </div>
    </FormModalShell>
  );
}
