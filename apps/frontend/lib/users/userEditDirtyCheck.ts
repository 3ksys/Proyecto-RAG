/**
 * userEditDirtyCheck.ts — pure dirty-state check for the "Editar usuario" modal
 * (ledger D.4 pristine / D.5 dirty, frames 943:23559 / 943:23575).
 *
 * The two Figma frames encode ONE interaction contract, visible only by diffing the
 * pair: "Guardar cambios" enables once something actually changed relative to the
 * user's ORIGINAL values (D.4: switch ON, nothing edited, button disabled — D.5: same
 * user, switch toggled OFF, button enabled). This function IS that contract — the
 * exact place a swapped `!==`/`===` or a dropped field would silently leave the button
 * in the wrong state (this sub-batch's designated mutation-test target).
 *
 * Compares `name`/`role`/`active` only — `email` is excluded on purpose: the modal
 * renders it disabled (cannot be changed in edit mode), so it can never contribute to
 * dirtiness.
 */

import type { EditableUserFields } from "@/types/users";

type ComparableFields = Pick<EditableUserFields, "name" | "role" | "active">;

export function hasUnsavedChanges(
  original: ComparableFields,
  current: ComparableFields
): boolean {
  return (
    original.name !== current.name ||
    original.role !== current.role ||
    original.active !== current.active
  );
}
