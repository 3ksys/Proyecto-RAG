/**
 * driveLinkErrors.ts — el texto que ve quien vincula o cambia el link de una
 * carpeta y Drive lo rechaza (lote-chico-rutas-y-errores, U5).
 *
 * Puro y total: cualquier entrada, incluida `null`, devuelve un texto. Lo usan
 * `LinkFolderModal` y `EditFolderModal`, que llaman al MISMO `PUT`.
 *
 * QUÉ SE LEE, Y CÓMO
 * -------------------
 * `status`, `problem.type`, `problem.code` y la marca `timeout` se leen
 * ESTRUCTURALMENTE, sin importar `ApiError`/`ApiTimeoutError` — mismo idioma
 * que `areaDeleteErrors.ts`. El `code` solo cuenta bajo SU `type`
 * (`drive-link-rejected`): el 409 de área en uso también trae un `code`, de
 * otro conjunto. El `detail` del servidor es un texto fijo en inglés para
 * clientes de API: NUNCA se muestra, y nunca trae el diagnóstico de Drive.
 *
 * ANTES
 * -----
 * El modal mostraba `err.message`, que era "HTTP 422: HTTP Error": el handler
 * genérico del backend enmascara el `detail` de todo 422/503 (hallazgo 63).
 *
 * Spec: api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive.
 */

import type { DriveLinkRejectedCode } from "@/types/api";

const DRIVE_LINK_REJECTED_TYPE = "https://mobeats.io/problems/drive-link-rejected";

/** Los cinco valores del conjunto cerrado del backend. */
export const DRIVE_LINK_REJECTED_CODES: readonly DriveLinkRejectedCode[] = [
  "not_parseable",
  "not_found",
  "access_denied",
  "credential_error",
  "unavailable",
];

const DRIVE_LINK_REJECTED_MESSAGES: Record<DriveLinkRejectedCode, string> = {
  not_parseable: "El link no es un link de carpeta de Google Drive.",
  not_found: "La carpeta no existe o no es visible para la cuenta de servicio.",
  access_denied: "La cuenta de servicio no tiene acceso de lectura a esa carpeta.",
  credential_error: "No se pudo verificar el link: la credencial de Drive falló.",
  unavailable: "No se pudo verificar el link: Drive no respondió. Reintentá.",
};

// `ux_collections_drive_folder`: la MISMA carpeta de Drive ya está vinculada a
// otra carpeta de la organización. El backend no dice cuál (podría ser de un
// área que quien llama no ve), así que este texto tampoco.
const ALREADY_LINKED_MESSAGE =
  "Esa carpeta de Drive ya está vinculada a otra carpeta de la organización. " +
  "Desvinculala allí primero.";

// Sin respuesta, el vínculo pudo haberse guardado: MUST NOT decir que no.
const TIMEOUT_MESSAGE =
  "No pudimos confirmar si el enlace se guardó. Revisá la carpeta antes de volver a intentar.";

const GENERIC_MESSAGE = "No se pudo vincular la carpeta. Intentá de nuevo.";

function isDriveLinkRejectedCode(value: unknown): value is DriveLinkRejectedCode {
  return (
    typeof value === "string" && (DRIVE_LINK_REJECTED_CODES as readonly string[]).includes(value)
  );
}

/**
 * @param fallback The generic copy of the calling surface: "vincular" in
 *   `LinkFolderModal`, "actualizar el enlace" in `EditFolderModal`.
 */
export function driveLinkErrorMessage(error: unknown, fallback: string = GENERIC_MESSAGE): string {
  const shape = error as {
    status?: number;
    timeout?: boolean;
    problem?: { type?: unknown; code?: unknown } | null;
  } | null;

  if (shape?.timeout === true) return TIMEOUT_MESSAGE;

  const problem = shape?.problem;
  if (problem?.type === DRIVE_LINK_REJECTED_TYPE && isDriveLinkRejectedCode(problem.code)) {
    return DRIVE_LINK_REJECTED_MESSAGES[problem.code];
  }

  if (shape?.status === 409) return ALREADY_LINKED_MESSAGE;

  return fallback;
}
