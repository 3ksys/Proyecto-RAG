/**
 * invitationLine.ts — la línea secundaria que la tabla de Usuarios muestra bajo
 * el `UserStatusPill` de un `pending` (usuarios-invitacion-y-borrado, D9).
 *
 * Pura y total. Precedencia de la spec
 * (`frontend-app-shell §la-fila-de-un-pending-muestra-el-estado-de-su-invitacion`):
 *
 * 1. `invitation.last_error` no nulo → "Invitación no enviada";
 * 2. si no, `invitation.last_sent_at` → "Invitación enviada el {dd/mm}" (fecha
 *    LOCAL de quien mira);
 * 3. si no, nada (`null`).
 *
 * Un usuario que no está `pending` no tiene línea, aunque llegara un estado.
 *
 * La línea es INFORMATIVA: no entra al buscador ni al orden de la columna
 * Estado (`lib/users/usersFilter.ts`, `lib/users/usersSort.ts`), que siguen
 * leyendo sólo la etiqueta del estado. Por eso vive acá y no en esos módulos.
 */

import type { UserRecord } from "@/types/users";

function localDayMonth(iso: string): string | null {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  const day = String(date.getDate()).padStart(2, "0");
  const month = String(date.getMonth() + 1).padStart(2, "0");
  return `${day}/${month}`;
}

export function invitationLineText(user: Pick<UserRecord, "status" | "invitation">): string | null {
  if (user.status !== "pending" || user.invitation === null) return null;
  if (user.invitation.last_error !== null) return "Invitación no enviada";
  if (user.invitation.last_sent_at === null) return null;
  const dayMonth = localDayMonth(user.invitation.last_sent_at);
  return dayMonth === null ? null : `Invitación enviada el ${dayMonth}`;
}
