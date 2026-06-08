/**
 * SourceConfigFields.tsx — Pure presentation molecule.
 *
 * Renders CONDITIONAL input fields based on the active source type.
 * Fields match EXACTLY the backend discriminated union (source_config.py).
 * Props in, events out. MUST NOT import lib/api, lib/auth, or any global store.
 *
 * Design §5 (AD-B6-5): field names mirror Pydantic field names exactly.
 * Spec requirement: source-config-fields-condicionales-por-tipo
 */

import type { SourceType, SourceConfig } from "@/types/api";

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
      <label htmlFor={`field-${name}`} className="text-sm font-medium text-gray-700">
        {label}
      </label>
      <input
        id={`field-${name}`}
        name={name}
        type="text"
        value={value}
        onChange={onChange}
        placeholder={placeholder ?? label}
        className="block w-full rounded-md border border-gray-300 px-3 py-2 text-sm shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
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
export function SourceConfigFields({ sourceType, onChange, values = {} }: SourceConfigFieldsProps) {
  function handleFieldChange(fieldName: string) {
    return (e: React.ChangeEvent<HTMLInputElement>) => {
      onChange({ [fieldName]: e.target.value } as Partial<SourceConfig>);
    };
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
          <Field
            name="filename"
            label="Filename"
            value={values["filename"]}
            onChange={handleFieldChange("filename")}
            placeholder="document.pdf"
          />
          <Field
            name="content_type"
            label="Content Type"
            value={values["content_type"]}
            onChange={handleFieldChange("content_type")}
            placeholder="application/pdf"
          />
        </div>
      );

    default: {
      // TypeScript exhaustiveness check — assigns to never to catch unhandled variants
      sourceType satisfies never;
      return null;
    }
  }
}
