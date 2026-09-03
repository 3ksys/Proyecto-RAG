/**
 * memberSubjectDraft.ts — el borrador del sujeto de Miembro que manejan los dos
 * formularios: el alta (`NewUserModal`) y la asignación (`EditUserModal`).
 *
 * POR QUÉ LAS TRES REGLAS DEL BACKEND SE ESCRIBEN TAMBIÉN ACÁ
 * -----------------------------------------------------------
 * El servidor las valida y responde 422; eso no se toca y sigue siendo la
 * autoridad. Lo que este módulo agrega es que la UI **no pueda ARMAR** la
 * disyunción inválida, que es distinto de que el servidor la rechace: un
 * formulario que deja mandar "Área sin Nivel" y contesta 422 le enseña al
 * usuario que el sistema está roto.
 *
 * Y el 422 no es cosmético: un usuario con Área y sin Nivel no tendría NINGÚN
 * grant posible, porque `level_area_access` está keyeada por `(área, nivel)`.
 * "Área sola" no denota nada.
 *
 * UNA SOLA COPIA DEL PREDICADO, POR LA MISMA RAZÓN QUE EN EL BACKEND
 * ------------------------------------------------------------------
 * `SubjectAssignmentMixin` existe en Pydantic para que el alta y la asignación
 * compartan la forma; este módulo es su contraparte del lado del cliente. Dos
 * copias divergen, y la forma de la divergencia sería la peor: un cuerpo que un
 * formulario rechaza y el otro acepta.
 *
 * LA CADENA VACÍA ES "NO ELEGIDO", Y NO VIAJA
 * --------------------------------------------
 * `""` es el valor del `<option>` placeholder de un `<select>`. Mandarlo sería
 * un id inexistente (422 `unknown area or level`), y en el PATCH la diferencia
 * es funcional: el cuerpo con los tres en `null` RETIRA el sujeto.
 */

export interface MemberSubjectDraft {
  areaId: string;
  subareaId: string;
  levelId: string;
}

export const EMPTY_MEMBER_SUBJECT_DRAFT: MemberSubjectDraft = {
  areaId: "",
  subareaId: "",
  levelId: "",
};

/**
 * Qué le falta al borrador, o `null` si está listo para mandar.
 *
 * Devuelve QUÉ falta y no un booleano: el mensaje inline nombra el campo, igual
 * que el 422 del backend ("missing: level_id"). Un booleano obligaría a la UI a
 * recalcular el motivo, o —peor— a decir "revisá los campos".
 */
export type MemberSubjectDraftProblem = "missing-area" | "missing-level" | "subarea-without-pair";

function chosen(value: string): boolean {
  return value.trim().length > 0;
}

export function memberSubjectDraftProblem(
  draft: MemberSubjectDraft
): MemberSubjectDraftProblem | null {
  const hasArea = chosen(draft.areaId);
  const hasLevel = chosen(draft.levelId);
  const hasSubarea = chosen(draft.subareaId);

  // El ORDEN de las tres comprobaciones es el del backend, y no es indiferente:
  // con Área y Sub-área y sin Nivel, lo que falta es el Nivel — decir
  // "la Sub-área necesita el par" mandaría a sacar la Sub-área, que es lo
  // contrario de lo que resuelve el caso.
  if (hasArea && !hasLevel) return "missing-level";
  if (hasLevel && !hasArea) return "missing-area";
  if (!hasLevel && hasSubarea) return "subarea-without-pair";
  return null;
}

/** El par completo, o ninguno. El sujeto es OPCIONAL: vacío es válido. */
export function isMemberSubjectDraftComplete(draft: MemberSubjectDraft): boolean {
  return memberSubjectDraftProblem(draft) === null;
}

export interface SubjectPayload {
  area_id: string | null;
  subarea_id: string | null;
  level_id: string | null;
}

/** El borrador al cable: la cadena vacía se convierte en `null`, nunca viaja. */
export function toSubjectPayload(draft: MemberSubjectDraft): SubjectPayload {
  return {
    area_id: chosen(draft.areaId) ? draft.areaId : null,
    subarea_id: chosen(draft.subareaId) ? draft.subareaId : null,
    level_id: chosen(draft.levelId) ? draft.levelId : null,
  };
}

/**
 * Cambiar de Área LIMPIA el Nivel y la Sub-área.
 *
 * La incoherencia cross-área es la que NINGUNA constraint cubre: `area_levels`
 * y `subareas` apuntan a `areas` por separado, así que el Nivel 2 de Tecnología
 * con la Sub-área de Marketing satisface las dos FKs compuestas y sólo lo
 * rechaza la comparación del handler. Conservar los ids al cambiar de Área haría
 * que el formulario ARME exactamente ese cuerpo.
 *
 * Reelegir la MISMA Área no borra nada: el `<select>` puede disparar `change`
 * con el mismo valor, y perder el Nivel elegido por eso sería un control que
 * castiga al usuario por tocarlo.
 */
export function withArea(draft: MemberSubjectDraft, areaId: string): MemberSubjectDraft {
  if (areaId === draft.areaId) return draft;
  return { areaId, levelId: "", subareaId: "" };
}

/**
 * El sentido inverso de `toSubjectPayload`: el `UserSubject` del cable (PR3b,
 * `types/api.ts`) al borrador que los tres `<select>` pueden editar.
 *
 * Usado por `EditUserModal` para prellenar el formulario desde el sujeto
 * ACTUAL de la fila. `null` se vuelve `""` — el valor del `<option>` placeholder
 * — y no al revés: la conversión sólo viaja en la dirección "leer un sujeto
 * existente", nunca "construir uno para mandar" (eso lo sigue haciendo
 * `toSubjectPayload`).
 */
export function draftFromSubject(subject: {
  area_id: string | null;
  subarea_id: string | null;
  level_id: string | null;
}): MemberSubjectDraft {
  return {
    areaId: subject.area_id ?? "",
    subareaId: subject.subarea_id ?? "",
    levelId: subject.level_id ?? "",
  };
}
