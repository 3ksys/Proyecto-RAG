/**
 * MemberSubjectFields.tsx — Pure presentation molecule.
 *
 * Los tres campos del sujeto de Miembro —Área, Nivel, Sub-área— ENCADENADOS: el
 * Nivel elegible y la Sub-área elegible salen del Área elegida.
 *
 * REEMPLAZA A `RoleSelectField`
 * ------------------------------
 * Ese componente ofrecía los 5 valores de un enum retirado, así que cada una de
 * sus opciones producía un cuerpo que el servidor rechazaba. El sujeto no es un
 * escalar: es Administrador (que este componente NO dibuja — el padre lo
 * esconde entero) o Área + Nivel + Sub-área opcional.
 *
 * LO QUE ESTE COMPONENTE TIENE QUE VOLVER INEXPRESABLE
 * -----------------------------------------------------
 * No alcanza con que el backend rechace lo inválido; el formulario no tiene que
 * poder armarlo:
 *
 * 1. **Un Nivel de otra Área.** La incoherencia cross-área satisface las dos
 *    FKs compuestas y sólo la rechaza el handler, así que las opciones de Nivel
 *    salen SIEMPRE del Área elegida, y cambiar de Área limpia lo elegido
 *    (`withArea`).
 * 2. **Un id inexistente.** Las opciones son las del catálogo real
 *    (`GET /areas`), nunca los tres Niveles sintetizados desde su número.
 *
 * "SIN ASIGNAR" ES UNA OPCIÓN REAL, NO UN PLACEHOLDER DESHABILITADO
 * ------------------------------------------------------------------
 * El sujeto es OPCIONAL: no elegir Área es una decisión válida que deja a la
 * persona en el mismo estado que un auto-aprovisionado. Un placeholder
 * `disabled` —como el "Seleccionar rol" que tenía `RoleSelectField`— diría lo
 * contrario, y además haría imposible VOLVER a "sin asignar" en el modal de
 * asignación, que es la rama que revierte un error.
 *
 * PURE: sin hooks (más allá de `useId`), sin store, sin HTTP. El catálogo y el
 * valor llegan como props.
 */

import { useId } from "react";
import { ChevronDown } from "lucide-react";
import {
  UNASSIGNED_SUBJECT_LABEL,
  levelDisplayName,
} from "@/lib/users/userSubject";
import { memberSubjectDraftProblem, withArea } from "@/lib/users/memberSubjectDraft";
import type { MemberSubjectDraft } from "@/lib/users/memberSubjectDraft";
import type { Area } from "@/types/api";

export interface MemberSubjectFieldsProps {
  value: MemberSubjectDraft;
  /** El catálogo real de `GET /areas` — nunca derivado de la lista de usuarios. */
  areas: Area[];
  onChange: (next: MemberSubjectDraft) => void;
  disabled?: boolean;
}

/**
 * La clase de los tres `<select>` va ESCRITA EN CADA CONTROL, no en una
 * constante compartida, y no es un descuido de DRY.
 *
 * `tests/unit/native-control-themed-background.test.ts` escanea el TEXTO de
 * cada tag nativo buscando un `bg-*` sin prefijo de variante, porque un control
 * sin fondo declarado hereda el blanco por defecto del navegador — el defecto
 * que ya aparecio como una caja blanca sobre pantalla oscura en el composer del
 * chat. Un `className={SELECT_CLASS}` es INVISIBLE para ese escaneo: el guard no
 * puede distinguir 'tiene fondo' de 'no tiene', asi que un control sin fondo
 * pasaria escondido detras de la constante. Es la misma razon por la que el
 * resto de los controles nativos del repo llevan sus utilidades inline.
 */

/** El mensaje nombra el campo que falta, igual que el 422 del backend. */
const PROBLEM_MESSAGE: Record<
  Exclude<ReturnType<typeof memberSubjectDraftProblem>, null>,
  string
> = {
  "missing-level": "Elegí un Nivel: el Área sola no otorga ningún acceso.",
  "missing-area": "Elegí un Área: el Nivel pertenece a una.",
  "subarea-without-pair": "La Sub-área necesita un Área y un Nivel.",
};

export function MemberSubjectFields({
  value,
  areas,
  onChange,
  disabled,
}: MemberSubjectFieldsProps) {
  const idPrefix = useId();
  const areaFieldId = `${idPrefix}-area`;
  const levelFieldId = `${idPrefix}-level`;
  const subareaFieldId = `${idPrefix}-subarea`;

  const selectedArea = areas.find((area) => area.id === value.areaId) ?? null;
  const levels = selectedArea?.levels ?? [];
  const subareas = selectedArea?.subareas ?? [];
  const problem = memberSubjectDraftProblem(value);

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <label htmlFor={areaFieldId} className="text-sm font-medium text-foreground">
          Área
        </label>
        <div className="relative flex items-center">
          <select
            id={areaFieldId}
            value={value.areaId}
            disabled={disabled}
            onChange={(e) => onChange(withArea(value, e.target.value))}
            className="block w-full appearance-none rounded-m3-xl border border-input bg-background px-3 py-2 pr-9 text-sm text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <option value="">{UNASSIGNED_SUBJECT_LABEL}</option>
            {areas.map((area) => (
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
        <label htmlFor={levelFieldId} className="text-sm font-medium text-foreground">
          Nivel
        </label>
        <div className="relative flex items-center">
          <select
            id={levelFieldId}
            value={value.levelId}
            // Deshabilitado sin Área, y no simplemente vacío: un `<select>`
            // habilitado con una sola opción vacía se lee como un control roto.
            disabled={disabled || selectedArea === null}
            onChange={(e) => onChange({ ...value, levelId: e.target.value })}
            className="block w-full appearance-none rounded-m3-xl border border-input bg-background px-3 py-2 pr-9 text-sm text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <option value="">Seleccionar Nivel</option>
            {levels.map((level) => (
              <option key={level.id} value={level.id}>
                {levelDisplayName(level.level_number, level.alias)}
              </option>
            ))}
          </select>
          <span className="pointer-events-none absolute right-3 flex items-center text-muted-foreground">
            <ChevronDown className="h-4 w-4" aria-hidden="true" />
          </span>
        </div>
        {selectedArea !== null && levels.length === 0 && (
          <p className="text-xs text-muted-foreground">
            Esta Área todavía no tiene Niveles, así que no se le puede asignar nadie.
          </p>
        )}
      </div>

      <div className="flex flex-col gap-1">
        <label htmlFor={subareaFieldId} className="text-sm font-medium text-foreground">
          Sub-área
        </label>
        <div className="relative flex items-center">
          <select
            id={subareaFieldId}
            value={value.subareaId}
            disabled={disabled || selectedArea === null || subareas.length === 0}
            onChange={(e) => onChange({ ...value, subareaId: e.target.value })}
            className="block w-full appearance-none rounded-m3-xl border border-input bg-background px-3 py-2 pr-9 text-sm text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <option value="">Sin Sub-área</option>
            {subareas.map((subarea) => (
              <option key={subarea.id} value={subarea.id}>
                {subarea.name}
              </option>
            ))}
          </select>
          <span className="pointer-events-none absolute right-3 flex items-center text-muted-foreground">
            <ChevronDown className="h-4 w-4" aria-hidden="true" />
          </span>
        </div>
        {/* El caso NORMAL de todo despliegue hoy: `subareas` no tiene ningún
            escritor. Decirlo es la verdad; un select vacío parecería un bug. */}
        {selectedArea !== null && subareas.length === 0 && (
          <p className="text-xs text-muted-foreground">
            Esta Área no tiene Sub-áreas. Es un dato informativo y opcional.
          </p>
        )}
      </div>

      {problem !== null && (
        <p className="text-xs text-destructive" role="alert">
          {PROBLEM_MESSAGE[problem]}
        </p>
      )}
    </div>
  );
}
