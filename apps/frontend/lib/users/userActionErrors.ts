/**
 * userActionErrors.ts — la copia que ve un administrador cuando el backend
 * rechaza una acción de gestión de usuarios (usuarios-invitacion-y-borrado, D9).
 *
 * Puro: cualquier entrada, incluida `null`, devuelve una copia o `null`.
 *
 * SE DECIDE POR `problem.code`, NUNCA POR `status`
 * -------------------------------------------------
 * Los rechazos traen un `code` cerrado como extensión del problem+json
 * (`api-endpoints §los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado`).
 * Cuatro códigos comparten 409 y dos comparten 429: una decisión por `status`
 * no los distingue, y el `detail` es un texto fijo en inglés pensado para logs
 * que NUNCA se muestra. Los headers tampoco se leen (`ApiError` no los expone):
 * el 429 se explica por su `code`.
 *
 * `status`, `problem.code` y `problem.allowed_domains` se leen
 * ESTRUCTURALMENTE, sin importar `ApiError` de `lib/api/client.ts` — mismo
 * idioma que `lib/areas/areaDeleteErrors.ts`.
 *
 * `null` = "no hay copia propia": un `code` ausente, desconocido o un rechazo
 * de dominio sin lista utilizable. El llamante aplica entonces su criterio
 * genérico (el mismo que la asignación de Área y Nivel); acá no se inventa una
 * copia para un caso que la spec no nombra.
 *
 * DOS COPIAS DE DOMINIO, POR CONTEXTO
 * ------------------------------------
 * El alta dice "Solo se pueden dar de alta mails de {dominios}." y las acciones
 * del modal de usuario (el reenvío) "Solo se pueden invitar mails de
 * {dominios}.". No es una inconsistencia: es la misma regla dicha desde la
 * acción que la disparó. `{dominios}` se arma desde `allowed_domains`, nunca a
 * mano (`joinAllowedDomains`).
 *
 * Spec: frontend-app-shell §el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado,
 * §el-alta-de-usuario-no-promete-un-mail-que-no-se-envia.
 */

import type { UserActionErrorCode } from "@/types/api";

/** Desde dónde se disparó la acción: el alta, o una acción del modal de usuario. */
export type UserActionErrorContext = "create" | "action";

/** El conjunto cerrado de `code`, en el orden de la tabla de la spec. */
export const USER_ACTION_ERROR_CODES: readonly UserActionErrorCode[] = [
  "invitation_cooldown",
  "invitation_daily_limit",
  "user_not_pending",
  "last_active_admin",
  "self_action_forbidden",
  "user_referenced",
  "invitations_disabled",
  "email_domain_not_allowed",
];

/** Las copias que NO dependen de la respuesta. El dominio se arma aparte. */
const FIXED_COPY: Record<Exclude<UserActionErrorCode, "email_domain_not_allowed">, string> = {
  invitation_cooldown: "Ya enviamos una invitación hace menos de un minuto.",
  invitation_daily_limit: "Ya se enviaron 5 invitaciones en las últimas 24 horas.",
  user_not_pending: "Este usuario ya no está pendiente. Actualizá la lista.",
  last_active_admin:
    "No se puede desactivar: es el último administrador activo de la organización.",
  self_action_forbidden: "No podés eliminar ni desactivar tu propio usuario.",
  user_referenced: "No se puede eliminar este usuario. Desactivalo en su lugar.",
  invitations_disabled: "El envío de invitaciones no está habilitado.",
};

const DOMAIN_COPY_PREFIX: Record<UserActionErrorContext, string> = {
  create: "Solo se pueden dar de alta mails de",
  action: "Solo se pueden invitar mails de",
};

/** Uno → "a"; dos → "a o b"; tres o más → "a, b o c". */
export function joinAllowedDomains(domains: readonly string[]): string {
  if (domains.length <= 1) return domains[0] ?? "";
  return `${domains.slice(0, -1).join(", ")} o ${domains[domains.length - 1]}`;
}

function isUserActionErrorCode(value: unknown): value is UserActionErrorCode {
  return (
    typeof value === "string" && (USER_ACTION_ERROR_CODES as readonly string[]).includes(value)
  );
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((d): d is string => typeof d === "string") : [];
}

/** La copia del `code` del rechazo, o `null` si no hay una propia (ver docstring). */
export function userActionErrorCopy(
  error: unknown,
  context: UserActionErrorContext
): string | null {
  const problem = (error as { problem?: Record<string, unknown> | null } | null)?.problem;
  const code = problem?.code;
  if (!isUserActionErrorCode(code)) return null;

  if (code === "email_domain_not_allowed") {
    const domains = stringList(problem?.allowed_domains);
    if (domains.length === 0) return null;
    return `${DOMAIN_COPY_PREFIX[context]} ${joinAllowedDomains(domains)}.`;
  }
  return FIXED_COPY[code];
}

/** Las acciones que esperan a SES y por eso pueden cortarse por tiempo habiendo ocurrido. */
export type UserTimeoutAction = "create" | "resend";

const TIMEOUT_COPY: Record<UserTimeoutAction, string> = {
  create:
    "La creación tardó demasiado. Puede que el usuario se haya creado igual: revisá la lista antes de volver a intentarlo.",
  resend:
    "El reenvío tardó demasiado. Puede que la invitación se haya enviado igual: revisá el detalle del usuario antes de reintentar.",
};

/**
 * La copia de un corte POR TIEMPO (review RESILIENCE-001), o `null` si el error
 * no lo es.
 *
 * Un corte por tiempo no es un rechazo: el servidor pudo haber creado el
 * usuario o enviado el mail igual. Por eso la copia NO es comprometida y nunca
 * invita a "intentar de nuevo" a ciegas: dice dónde mirar primero. Se lee el
 * marcador ESTRUCTURAL `timeout === true` de `ApiTimeoutError`, sin importar
 * `lib/api/client.ts` (mismo idioma que `status` y `problem.code`).
 */
export function userActionTimeoutCopy(error: unknown, action: UserTimeoutAction): string | null {
  const timedOut = (error as { timeout?: unknown } | null | undefined)?.timeout === true;
  return timedOut ? TIMEOUT_COPY[action] : null;
}
