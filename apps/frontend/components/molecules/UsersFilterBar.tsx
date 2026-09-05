/**
 * UsersFilterBar.tsx — Pure presentation molecule.
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503). El filtro
 * más el botón "Nuevo usuario".
 *
 * PR3b — "ROL" MUERE, LO REEMPLAZA "ACCESO" (EL SUJETO)
 * ------------------------------------------------------
 * El dropdown ofrecía los 5 roles del enum retirado leídos de `ROLE_LABELS`, y
 * filtraba sobre `UserRecord.role`, un campo que `GET /users` dejó de emitir en
 * PR2b: **cada una de las cinco opciones devolvía cero filas**. Un filtro que
 * no puede devolver nada se lee como "no hay nadie así", que es peor que no
 * ofrecerlo.
 *
 * LAS OPCIONES LLEGAN COMO PROP Y NO SE DERIVAN ACÁ
 * --------------------------------------------------
 * Este componente sigue siendo PURO —sin hooks, sin store, sin HTTP—, así que
 * las calcula el llamante con `subjectFilterOptions` sobre las filas cargadas.
 * Eso es correcto para FILTRAR: sólo se puede filtrar lo que se cargó, y
 * ofrecer un Área que ninguna fila tiene sería un filtro vacío otra vez.
 *
 * **Y es exactamente la derivación que el ALTA no puede usar.** Las opciones
 * asignables salen de `GET /areas` (`lib/api/useAreas.ts`): derivadas de la
 * lista, la primera persona de un Área no sería creable nunca y un Área nueva
 * sería invisible. Las dos derivaciones se ven iguales y sólo una es válida.
 *
 * "Nuevo usuario": deshabilitado SÓLO cuando no hay `onNewUser`.
 */

import { Plus } from "lucide-react";
import type { SubjectFilterOption, SubjectFilterValue } from "@/lib/users/userSubject";

export interface UsersFilterBarProps {
  subjectFilter: SubjectFilterValue;
  /** Derivadas de las filas cargadas por el llamante — ver el header. */
  subjectOptions: SubjectFilterOption[];
  onSubjectFilterChange: (value: SubjectFilterValue) => void;
  /** Omit to keep the "Nuevo usuario" button disabled -- see the header note. */
  onNewUser?: () => void;
}

export function UsersFilterBar({
  subjectFilter,
  subjectOptions,
  onSubjectFilterChange,
  onNewUser,
}: UsersFilterBarProps) {
  return (
    <div className="flex items-center justify-between gap-6">
      <div className="flex flex-wrap items-end gap-6">
        {/* Acceso — filtro por sujeto sobre la lista real de GET /users. */}
        <div className="flex flex-col gap-1">
          <label htmlFor="users-filter-subject" className="text-xs text-muted-foreground">
            Acceso
          </label>
          <select
            id="users-filter-subject"
            aria-label="Acceso"
            value={subjectFilter}
            onChange={(e) => onSubjectFilterChange(e.target.value as SubjectFilterValue)}
            className="rounded-md border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            {/* Ni una opción declarada acá, ni siquiera "Todos": el llamante
                manda la lista COMPLETA. Agregar una fija abriría la puerta a
                que este componente ofrezca un filtro que no filtra nada, que es
                el defecto que la versión anterior tenía cinco veces. */}
            {subjectOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <button
        type="button"
        onClick={onNewUser}
        disabled={!onNewUser}
        title={
          onNewUser ? undefined : "Disponible cuando el alta de usuarios esté implementada."
        }
        className="flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-accent-foreground disabled:cursor-not-allowed disabled:opacity-60"
      >
        <Plus className="size-5" aria-hidden="true" />
        Nuevo usuario
      </button>
    </div>
  );
}
