/**
 * userSubject.ts — el SUJETO de un usuario, y las opciones de FILTRO.
 *
 * PR3b. Reemplaza al vocabulario del rol: el modelo nuevo no tiene un escalar
 * que responda "qué es esta persona", tiene un sujeto con FORMA —Administrador,
 * o Área (+ Sub-área opcional) + Nivel, o todavía ninguno—.
 *
 * LOS TRES ESTADOS SON REALES, Y EL TERCERO ES EL QUE SE DIBUJABA EN BLANCO
 * -------------------------------------------------------------------------
 * `GET /users` usa `LEFT JOIN` a propósito: un usuario sin sujeto es el estado
 * NORMAL de un alta self-service (PR2a cerró su fail-open, así que no recibe
 * ningún acceso hasta que un administrador le asigna Área y Nivel). La versión
 * anterior de la tabla renderizaba `ROLE_LABELS[user.role]` con `role` ya
 * retirado del payload, o sea `ROLE_LABELS[undefined]` → `undefined`, que React
 * dibuja como celda VACÍA. **Y el silencio es el defecto**: si se ve vacío, el
 * único que puede arreglarlo no se da cuenta.
 *
 * LA TRAMPA DE DERIVACIÓN — DOS QUE SE VEN IGUALES Y SÓLO UNA ES VÁLIDA
 * ----------------------------------------------------------------------
 * `subjectFilterOptions` deriva las opciones de las filas YA CARGADAS, y es
 * correcto: sólo se puede filtrar lo que se cargó.
 *
 * Las opciones **asignables** del alta MUST NOT derivarse igual —salen de
 * `GET /areas` (`lib/api/useAreas.ts`)—, porque derivadas de la lista la
 * PRIMERA persona de un Área no sería creable nunca y un Área recién creada
 * sería invisible. Es una trampa de arranque con la firma de funcionar.
 */

import type { UserSubject } from "@/types/api";
import type { UserRecord } from "@/types/users";

/**
 * La etiqueta del sujeto Admin. Vive acá y NO es `ROLE_LABELS.org_admin`: el
 * sujeto Admin del modelo nuevo no es el rol `org_admin` del enum retirado, y
 * hacerlos coincidir por reusar la clave sugeriría que sí.
 */
export const ADMIN_SUBJECT_LABEL = "Administrador";

/**
 * La señal de "todavía no tiene acceso". Es una CONSTANTE y no una cadena
 * suelta porque la comparten la celda de la tabla, la opción del filtro y el
 * modal de asignación: tres textos distintos para el mismo estado harían
 * dudar de si son el mismo estado.
 */
export const UNASSIGNED_SUBJECT_LABEL = "Sin asignar";

/** El motivo, no sólo la etiqueta: qué le falta y quién lo arregla. */
export const UNASSIGNED_SUBJECT_HINT =
  "Sin acceso: asignale un Área y un Nivel para que pueda consultar.";

export type SubjectState = "admin" | "member" | "unassigned";

/** El valor del filtro. `area:` prefijado para que un `<select>` lo transporte. */
export type SubjectFilterValue = "all" | "admin" | "unassigned" | `area:${string}`;

export interface SubjectFilterOption {
  value: SubjectFilterValue;
  label: string;
}

/**
 * Cuál de los tres estados es este sujeto.
 *
 * El centinela del estado Miembro es `level_id` y NO `area_id` ni `subarea_id`,
 * y la elección importa: los grants de contenido están keyeados por
 * `(área, nivel)` en `level_area_access`, así que sin Nivel no hay NINGÚN grant
 * posible. Una fila con Sub-área y sin Nivel —que el backend rechaza con 422,
 * pero que una fila vieja podría tener— se reporta como `unassigned`: mostrarla
 * como Miembro prometería un acceso inexistente.
 */
export function subjectState(subject: UserSubject): SubjectState {
  if (subject.is_admin) return "admin";
  if (subject.level_id !== null && subject.level_id !== undefined) return "member";
  return "unassigned";
}

/**
 * El nombre visible de un Nivel: el alias cuando existe, el número cuando no.
 *
 * El alias es el nombre que la organización le puso al Nivel —`areas-folders-levels`
 * lo declara sin efecto funcional pero visible— y el número es su identidad
 * estable. Una cadena vacía NO es un nombre: se trata como ausente, porque
 * mostrarla dejaría la etiqueta del sujeto terminando en un guion.
 */
export function levelDisplayName(
  levelNumber: number,
  // `undefined` ademas de `null`: `Claims.level.alias` es opcional en el
  // token y `UserSubject.level_alias` es nullable. Aceptar los dos evita que
  // el llamante decida entre un `??` y un `!`, y el `!` es como un campo
  // ausente se convierte en la cadena "undefined" en pantalla.
  alias: string | null | undefined
): string {
  const trimmed = alias?.trim();
  return trimmed ? trimmed : `Nivel ${levelNumber}`;
}

/**
 * La etiqueta del sujeto — SIEMPRE una cadena no vacía, y eso es el contrato.
 *
 * Escrita una vez y consumida por la tabla, el filtro y el modal: dos
 * composiciones a mano de la misma etiqueta divergen, y la forma de la
 * divergencia sería que la fila y el modal describan distinto a la misma
 * persona.
 */
export function subjectLabel(subject: UserSubject): string {
  const state = subjectState(subject);
  if (state === "admin") return ADMIN_SUBJECT_LABEL;
  if (state === "unassigned") return UNASSIGNED_SUBJECT_LABEL;

  // `level_number` puede faltar sólo en un payload roto (el backend lo trae del
  // mismo JOIN que el `level_id`). Se degrada al nombre del Área en vez de
  // imprimir "Nivel null".
  const levelName =
    subject.level_number === null
      ? null
      : levelDisplayName(subject.level_number, subject.level_alias);
  const parts = [subject.area_name, levelName].filter(
    (part): part is string => typeof part === "string" && part.trim().length > 0
  );
  return parts.length > 0 ? parts.join(" — ") : UNASSIGNED_SUBJECT_LABEL;
}

/**
 * Las opciones del filtro, DERIVADAS de las filas cargadas.
 *
 * "Todos" siempre; "Administrador" y "Sin asignar" sólo si alguna fila está en
 * ese estado; y una entrada por Área presente, ordenada por nombre. Ofrecer un
 * filtro que no puede devolver nada es peor que no ofrecerlo: se lee como
 * "no hay nadie en Marketing" cuando lo que pasa es que Marketing no cargó.
 */
export function subjectFilterOptions(users: UserRecord[]): SubjectFilterOption[] {
  const options: SubjectFilterOption[] = [{ value: "all", label: "Todos" }];

  if (users.some((user) => subjectState(user.subject) === "admin")) {
    options.push({ value: "admin", label: ADMIN_SUBJECT_LABEL });
  }
  if (users.some((user) => subjectState(user.subject) === "unassigned")) {
    options.push({ value: "unassigned", label: UNASSIGNED_SUBJECT_LABEL });
  }

  // Indexado por `area_id` y no por `area_name`: dos Áreas pueden llamarse
  // parecido, y colapsarlas por nombre mezclaría a gente de organigramas
  // distintos bajo una sola opción.
  const areas = new Map<string, string>();
  for (const user of users) {
    const { area_id: areaId, area_name: areaName } = user.subject;
    if (subjectState(user.subject) === "member" && areaId) {
      areas.set(areaId, areaName ?? areaId);
    }
  }
  const sorted = Array.from(areas.entries()).sort(([, a], [, b]) => a.localeCompare(b, "es"));
  for (const [areaId, areaName] of sorted) {
    options.push({ value: `area:${areaId}`, label: areaName });
  }

  return options;
}
