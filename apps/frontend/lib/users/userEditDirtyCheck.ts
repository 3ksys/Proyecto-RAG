/**
 * userEditDirtyCheck.ts — pure dirty-state check for the "Asignar acceso" modal
 * (ledger D.4 pristine / D.5 dirty, frames 943:23559 / 943:23575).
 *
 * The two Figma frames encode ONE interaction contract, visible only by diffing the
 * pair: "Guardar cambios" enables once something actually changed relative to the
 * user's ORIGINAL values. This function IS that contract — the exact place a swapped
 * `!==`/`===` or a dropped field would silently leave the button in the wrong state
 * (this sub-batch's designated mutation-test target).
 *
 * PR3b: LOS CAMPOS COMPARADOS CAMBIARON ENTEROS
 * ----------------------------------------------
 * Comparaba `name`/`role`/`active`, y **ninguno de los tres se puede editar por
 * API**: `PATCH /users/{id}` acepta SÓLO Área, Sub-área y Nivel. Ahora compara
 * borradores de sujeto (`MemberSubjectDraft`), que es lo único que se persiste.
 *
 * La Sub-área SÍ participa aunque no condicione ningún acceso: se persiste
 * (`users.subarea_id`), y excluirla dejaría el botón deshabilitado justo cuando
 * el único cambio del usuario es ése.
 */

import type { MemberSubjectDraft } from "@/lib/users/memberSubjectDraft";

export function hasUnsavedChanges(
  original: MemberSubjectDraft,
  current: MemberSubjectDraft
): boolean {
  return (
    original.areaId !== current.areaId ||
    original.levelId !== current.levelId ||
    original.subareaId !== current.subareaId
  );
}
