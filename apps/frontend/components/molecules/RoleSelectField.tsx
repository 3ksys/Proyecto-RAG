/**
 * RoleSelectField.tsx — Pure presentation molecule: the "Rol" dropdown shared by the
 * "Nuevo usuario" (ledger D.3, frame 943:23543) and "Editar usuario" (ledger D.4/D.5,
 * frames 943:23559/943:23575) modals — both frames show the SAME field (label "Rol",
 * an `arrow_drop_down` trailing glyph, one option per role), so this is extracted once
 * rather than declared twice.
 *
 * Renders as a native `<select>` styled to match `components/ui/text-field.tsx`'s input
 * recipe (label above, bordered box, trailing chevron) — the same simplification
 * `CreateSourceModal.tsx`'s "Tipo de fuente" field already applies for a real select
 * (native browser-drawn semantics over a custom listbox widget).
 *
 * Options are the 5 IMPLEMENTED roles (`ALL_USER_ROLES`/`ROLE_LABELS`), NOT the design's
 * 7 role names — see `types/users.ts` for why (same decision ledger D.1 already made).
 *
 * `value=""` renders the Figma frame's own "Seleccionar rol" placeholder as a selected,
 * disabled option — used by the CREATE modal (no role chosen yet). The EDIT modal never
 * passes `""`: its Rol field always starts pre-filled (ledger D.4's own "Rol pre-filled
 * value").
 *
 * PURE: no hooks besides `useId` (for a stable default id/label association), no store
 * reads. `onChange` is caller-supplied — this component owns no state.
 */

import { useId } from "react";
import { ChevronDown } from "lucide-react";
import { ROLE_LABELS } from "@/lib/auth/roleLabel";
import { ALL_USER_ROLES } from "@/types/users";
import type { UserRole } from "@/types/users";

export interface RoleSelectFieldProps {
  value: UserRole | "";
  onChange: (value: UserRole) => void;
  disabled?: boolean;
  id?: string;
}

export function RoleSelectField({ value, onChange, disabled, id }: RoleSelectFieldProps) {
  const generatedId = useId();
  const selectId = id ?? `role-select-field-${generatedId}`;

  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={selectId} className="text-sm font-medium text-foreground">
        Rol
      </label>
      <div className="relative flex items-center">
        <select
          id={selectId}
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value as UserRole)}
          className="block w-full appearance-none rounded-m3-xl border border-input bg-background px-3 py-2 pr-9 text-sm text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
        >
          <option value="" disabled>
            Seleccionar rol
          </option>
          {ALL_USER_ROLES.map((role) => (
            <option key={role} value={role}>
              {ROLE_LABELS[role]}
            </option>
          ))}
        </select>
        <span className="pointer-events-none absolute right-3 flex items-center text-muted-foreground">
          <ChevronDown className="h-4 w-4" aria-hidden="true" />
        </span>
      </div>
    </div>
  );
}
