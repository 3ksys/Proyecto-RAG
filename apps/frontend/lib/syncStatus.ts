/**
 * syncStatus.ts — the Spanish copy for every published sync state.
 *
 * drive-shared-drive-sync, tasks 3.8 / 3.12. Spec requirement:
 * `tabla-de-fuentes-una-columna-un-hecho` ("los estados de sync son
 * visualmente distinguibles") and `tipos-api-ts-espejan-contrato-backend-
 * congelado`.
 *
 * WHY A MODULE AND NOT A MAP INSIDE THE ROW COMPONENT. This is a pure
 * string->string mapping, so it is testable with ZERO mocks, and the property
 * that matters — one distinct label per published value, none missing — is a
 * statement about the map, not about a rendered cell. Testing it through the
 * component would need a render per state to prove something a single
 * `Object.keys` proves exactly.
 *
 * `Record<SyncStatus, string>` is the enforcement: because `SyncStatus` is a
 * union literal and NOT `string`, omitting one key is a compile error. That is
 * the whole reason the backend publishes a closed set — with `string` the map
 * would compile with six entries and `removed_in_drive` would render blank.
 *
 * COPY LANGUAGE: Spanish, because this is what the Tekiio Admin reads. The
 * identifiers on the wire stay English snake_case (tasks 0.1 note 1) — the
 * Spanish of the spec is the ACCESSIBLE LABEL, not the serialized value.
 */

import type { SyncStatus } from "@/types/api";

/**
 * The accessible label for each of the seven published states.
 *
 * Sentence case rather than the all-lowercase prose of the spec table: this is
 * user-facing copy rendered as a chip, and the words are the spec's own.
 *
 * `removed_in_drive` vs `suspended_by_move` is the pair that has to stay
 * distinct (C1). Under the R2 retention policy the raw copy survives BOTH, so
 * the label is the only thing separating "it was deleted in Drive and we kept
 * our copy" from "somebody moved it between folders" — and they ask the Admin
 * for different actions.
 */
export const SYNC_STATUS_LABELS: Record<SyncStatus, string> = {
  not_synced: "No sincronizada",
  pending: "Pendiente",
  synced: "Sincronizada",
  suspended_by_move: "Suspendida por movimiento",
  removed_in_drive: "Eliminada en Drive",
  access_lost: "Acceso perdido",
  ingestion_error: "Error de ingesta",
};

/** What a row shows when the response carried no sync state at all. */
export const UNKNOWN_SYNC_STATUS_LABEL = "Sin estado de sincronización";

/**
 * Resolve one source's sync label.
 *
 * A MISSING value degrades to "Sin estado de sincronización" and deliberately
 * NOT to "No sincronizada": the second one is a CLAIM about the source — that
 * it is outside Drive governance — and an absent field is not evidence for it.
 * The backend always sends one of the seven (it is `not_synced` for a source
 * with no Drive row, never `null`), so this branch only covers a response that
 * predates the field.
 */
export function syncStatusLabel(status: SyncStatus | undefined): string {
  if (status === undefined) {
    return UNKNOWN_SYNC_STATUS_LABEL;
  }
  return SYNC_STATUS_LABELS[status];
}
