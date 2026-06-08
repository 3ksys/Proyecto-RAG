/**
 * CreateSourceForm.tsx — Organism: source creation form.
 *
 * Integrates SourceTypeSelector + SourceConfigFields + name field.
 * Client-side validation mirrors the backend discriminated union (defensive).
 * Submit -> useCreateSource.mutate({project_id, name, config}) -> shows 201 queued result.
 * DOES NOT poll /jobs.
 * Hidden entirely when useCan('WRITE') returns false (viewer RBAC).
 *
 * Design §5, §0 (AD-B6-4, AD-B6-5)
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
import { useCreateSource } from "@/lib/api/useCreateSource";
import { useCan } from "@/lib/auth/useCan";
import { useActiveProjectId } from "@/stores/projectStore";
import type { SourceType, SourceConfig } from "@/types/api";

// ---------------------------------------------------------------------------
// Required fields per source type — mirrors backend discriminated union
// ---------------------------------------------------------------------------

const REQUIRED_CONFIG_FIELDS: Record<SourceType, string[]> = {
  google_drive: ["folder_id"],
  openproject: ["project_identifier", "api_url"],
  transcript: ["meeting_id"],
  video: ["video_url"],
  manual: ["filename", "content_type"],
};

// ---------------------------------------------------------------------------
// CreateSourceForm
// ---------------------------------------------------------------------------

export function CreateSourceForm() {
  const activeProjectId = useActiveProjectId();
  const canWrite = useCan("WRITE", activeProjectId ?? "");
  const { mutate, isPending, isSuccess, data } = useCreateSource();

  const [name, setName] = useState("");
  const [sourceType, setSourceType] = useState<SourceType>("google_drive");
  const [configValues, setConfigValues] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});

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

  function handleTypeChange(type: SourceType) {
    setSourceType(type);
    setConfigValues({});
    setErrors({});
  }

  return (
    <div className="mx-auto max-w-lg">
      <h2 className="mb-4 text-lg font-semibold text-gray-900">Crear fuente</h2>

      {/* Success: show queued result WITHOUT polling */}
      {isSuccess && data && (
        <div
          className="mb-4 rounded-md border border-green-200 bg-green-50 p-4"
          role="status"
        >
          <p className="text-sm font-medium text-green-800">
            Fuente creada correctamente
          </p>
          <p className="mt-1 text-sm text-green-700">
            ID: <span className="font-mono">{data.source_id}</span>
          </p>
          <p className="mt-1 text-sm text-green-700">
            Estado:{" "}
            <span className="font-mono font-medium">{data.status}</span>{" "}
            {data.status === "queued" && (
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
            className="block w-full rounded-md border border-gray-300 px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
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
          sourceType={sourceType}
          onChange={handleConfigChange}
          values={configValues}
        />

        {/* Config field errors */}
        {REQUIRED_CONFIG_FIELDS[sourceType].map((field) =>
          errors[field] ? (
            <p key={field} className="text-xs text-red-600" role="alert">
              {errors[field]}
            </p>
          ) : null
        )}

        {/* Submit button */}
        <button
          type="submit"
          disabled={isPending}
          aria-busy={isPending}
          data-testid="add-source-btn"
          className="w-full rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-60 disabled:cursor-not-allowed"
        >
          {isPending ? "Cargando..." : "Crear fuente"}
        </button>
      </form>
    </div>
  );
}
