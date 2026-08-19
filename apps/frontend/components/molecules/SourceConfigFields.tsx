/**
 * SourceConfigFields.tsx — Pure presentation molecule.
 *
 * Renders CONDITIONAL input fields based on the active source type.
 * Fields match EXACTLY the backend discriminated union (source_config.py).
 * Props in, events out. MUST NOT import lib/api, lib/auth, or any global store.
 *
 * `manual` (web-source-upload-and-delete SEV-004/D11, AMENDED by
 * sources-debt-paydown D13): the `content_type` <select>, sourced from the
 * optional `formats` prop, is now a visible OVERRIDE over a value
 * `CreateSourceForm` derives from the selected `File` — it is no longer the
 * SOLE input for the type. The select ALWAYS renders a selectable empty
 * `<option value="">` (its label varies with whether `formats` is empty),
 * so an undetermined type can never be rendered as the first real option by
 * accident (the second-upload-cycle defect this amendment fixes). The
 * `File` itself is reported through the additive `onFileChange` callback —
 * never through `onChange`, whose `values`/`config` shape stays
 * `Record<string, string>` unchanged so the 4 JSON-type branches keep their
 * original prop types (frozen decision 2). Reporting the selected file via
 * `onChange` would typecheck but silently send the string
 * `C:\fakepath\...\name.ext` instead of the file's bytes.
 *
 * Design §5 (AD-B6-5): field names mirror Pydantic field names exactly.
 * Spec requirement: source-config-fields-condicionales-por-tipo
 */

import type { SourceType, SourceConfig, SupportedFormat } from "@/types/api";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

export interface SourceConfigFieldsProps {
  /** The currently active source type (drives which fields render). */
  sourceType: SourceType;
  /** Called when any config field changes. Partial of the current type's config. */
  onChange: (config: Partial<SourceConfig>) => void;
  /** Current config values (controlled). */
  values?: Partial<Record<string, string>>;
  /**
   * Called with the selected `File` (or `null` on clear) for the `manual`
   * branch's file input. Additive — irrelevant to the other 4 source types.
   */
  onFileChange?: (file: File | null) => void;
  /** The currently selected file's name, for display purposes only. */
  selectedFileName?: string;
  /**
   * Registry-backed list of formats the `manual` content_type select derives
   * its options from. OPTIONAL (CF-4) — required would break every existing
   * render of the 4 non-manual types (and `tsc --noEmit`) since none of them
   * pass it. Omitted or empty renders a disabled/empty select, never a crash.
   */
  formats?: SupportedFormat[];
  /**
   * True while `useSupportedFormats` is fetching (manual only). RESIL-103:
   * without this, a loading fetch is indistinguishable from a failed fetch
   * or a genuinely empty registry — all three collapsed to the same silent
   * disabled/empty select.
   */
  formatsLoading?: boolean;
  /** True when the formats registry fetch failed (manual only). See above. */
  formatsError?: boolean;
}

// ---------------------------------------------------------------------------
// Field helper
// ---------------------------------------------------------------------------

interface FieldProps {
  name: string;
  label: string;
  value?: string;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  placeholder?: string;
}

function Field({ name, label, value = "", onChange, placeholder }: FieldProps) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={`field-${name}`} className="text-sm font-medium text-foreground">
        {label}
      </label>
      <input
        id={`field-${name}`}
        name={name}
        type="text"
        value={value}
        onChange={onChange}
        placeholder={placeholder ?? label}
        className="block w-full rounded-md border border-input px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// SourceConfigFields — conditional field renderer
// ---------------------------------------------------------------------------

/**
 * Renders the configuration fields for the selected source type.
 * Each branch matches EXACTLY the backend discriminated union fields.
 */
export function SourceConfigFields({
  sourceType,
  onChange,
  values = {},
  onFileChange,
  selectedFileName,
  formats = [],
  formatsLoading = false,
  formatsError = false,
}: SourceConfigFieldsProps) {
  function handleFieldChange(fieldName: string) {
    return (e: React.ChangeEvent<HTMLInputElement>) => {
      onChange({ [fieldName]: e.target.value } as Partial<SourceConfig>);
    };
  }

  function handleContentTypeChange(e: React.ChangeEvent<HTMLSelectElement>) {
    onChange({ content_type: e.target.value } as Partial<SourceConfig>);
  }

  function handleFileInputChange(e: React.ChangeEvent<HTMLInputElement>) {
    onFileChange?.(e.target.files?.[0] ?? null);
  }

  switch (sourceType) {
    case "google_drive":
      return (
        <Field
          name="folder_id"
          label="Folder ID"
          value={values["folder_id"]}
          onChange={handleFieldChange("folder_id")}
          placeholder="Google Drive folder ID"
        />
      );

    case "openproject":
      return (
        <div className="flex flex-col gap-3">
          <Field
            name="project_identifier"
            label="Project Identifier"
            value={values["project_identifier"]}
            onChange={handleFieldChange("project_identifier")}
            placeholder="OpenProject identifier"
          />
          <Field
            name="api_url"
            label="API URL"
            value={values["api_url"]}
            onChange={handleFieldChange("api_url")}
            placeholder="https://openproject.example.com"
          />
        </div>
      );

    case "transcript":
      return (
        <Field
          name="meeting_id"
          label="Meeting ID"
          value={values["meeting_id"]}
          onChange={handleFieldChange("meeting_id")}
          placeholder="Meeting identifier"
        />
      );

    case "video":
      return (
        <Field
          name="video_url"
          label="Video URL"
          value={values["video_url"]}
          onChange={handleFieldChange("video_url")}
          placeholder="https://video.example.com/v/..."
        />
      );

    case "manual":
      return (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="field-content_type" className="text-sm font-medium text-foreground">
              Tipo de contenido
            </label>
            <select
              id="field-content_type"
              name="content_type"
              value={values["content_type"] ?? ""}
              onChange={handleContentTypeChange}
              disabled={formats.length === 0 || formatsLoading}
              className="block w-full rounded-md border border-input bg-background px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {/* D13 safety net: an option matching "" is now STRUCTURAL,
                  not conditional on an empty registry, so an undetermined
                  content_type can never be rendered as the first real
                  option by accident — even if the derivation logic in
                  CreateSourceForm changes later. */}
              <option value="">
                {formats.length === 0 ? "No hay formatos disponibles" : "Seleccioná un tipo"}
              </option>
              {formats.map((format) => (
                <option key={format.content_type} value={format.content_type}>
                  {format.label}
                </option>
              ))}
            </select>
            {/* RESIL-103: distinguish loading/failed/empty — never collapse
                all three into the same silent "No hay formatos disponibles". */}
            {formatsLoading && (
              <p className="text-xs text-muted-foreground">Cargando formatos admitidos...</p>
            )}
            {!formatsLoading && formatsError && (
              <p className="text-xs text-danger" role="alert">
                No se pudieron cargar los formatos admitidos. Intentá de nuevo más tarde.
              </p>
            )}
          </div>

          <div className="flex flex-col gap-1">
            <label htmlFor="field-file" className="text-sm font-medium text-foreground">
              Archivo
            </label>
            <input
              id="field-file"
              name="file"
              type="file"
              onChange={handleFileInputChange}
              className="block w-full text-sm text-foreground file:mr-3 file:rounded-md file:border-0 file:bg-primary/10 file:px-3 file:py-2 file:text-sm file:font-medium file:text-primary hover:file:bg-primary/20"
            />
            {selectedFileName && (
              <p className="text-xs text-muted-foreground">Archivo elegido: {selectedFileName}</p>
            )}
          </div>
        </div>
      );

    default: {
      // TypeScript exhaustiveness check — assigns to never to catch unhandled variants
      sourceType satisfies never;
      return null;
    }
  }
}
