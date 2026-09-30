/**
 * driveLinkErrors.ts — el texto que ve quien vincula o cambia el link de una
 * carpeta y el `PUT` no lo acepta (lote-chico-rutas-y-errores, U5, y
 * vincular-carpeta-mensaje-de-duplicado).
 *
 * Puro y total: cualquier entrada, incluida `null`, devuelve un texto. Lo usan
 * `LinkFolderModal` y `EditFolderModal`, que llaman al MISMO `PUT`. Es el ÚNICO
 * mapeo de ese endpoint: `folderLinkErrors.ts` (el 409 de carpeta duplicada) se
 * fusionó acá en la corrección RELIABILITY-001, porque dos mapeos del mismo
 * rechazo —uno en el contenedor, otro en el modal— era exactamente lo que dejó
 * inalcanzable al segundo.
 *
 * QUÉ SE LEE, Y CÓMO
 * -------------------
 * `problem.type`, `problem.code`, los miembros de extensión y la marca `timeout`
 * se leen ESTRUCTURALMENTE, sin importar `ApiError`/`ApiTimeoutError` — mismo
 * idioma que `areaDeleteErrors.ts`. Se mapea por `type`, NUNCA por `detail` ni
 * por `status`: el `detail` del servidor es un texto fijo en inglés para
 * clientes de API, nunca se muestra y nunca trae el diagnóstico de Drive; y un
 * 409 con otro `type` es otro conflicto. El `code` solo cuenta bajo SU `type`
 * (`drive-link-rejected`): el 409 de área en uso también trae un `code`, de
 * otro conjunto.
 *
 * CARPETA YA VINCULADA: NO HAY "DESVINCULAR"
 * -------------------------------------------
 * El 409 `drive-folder-already-linked` trae, cuando el backend pudo ubicarla,
 * `linked_area_name` y `linked_sensitivity`. No existe una acción para
 * desvincular una carpeta (deuda declarada), así que el texto no la sugiere: dice
 * la causa y que se use otra carpeta. Reintentar nunca funciona, por eso tampoco
 * dice "intentá de nuevo". Sin los miembros (una carrera) o con una sensibilidad
 * que este cliente no conoce, la versión sin nombre.
 *
 * ANTES
 * -----
 * El modal mostraba `err.message`, que era "HTTP 422: HTTP Error": el handler
 * genérico del backend enmascara el `detail` de todo 422/503 (hallazgo 63).
 *
 * Spec: api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive y
 * §put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada.
 */

import type { DriveLinkRejectedCode } from "@/types/api";

const DRIVE_LINK_REJECTED_TYPE = "https://mobeats.io/problems/drive-link-rejected";

const DRIVE_FOLDER_ALREADY_LINKED_TYPE =
  "https://mobeats.io/problems/drive-folder-already-linked";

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

/**
 * Los mismos textos que `LEVEL_LABELS` de `components/atoms/LevelLabel.tsx`.
 * Se repiten acá a propósito: `lib/` no importa de `components/` (ningún módulo
 * de `lib/` lo hace), y este mapa lo fija `driveLinkErrors.test.ts` con los
 * tres textos literales.
 */
const SENSITIVITY_LABELS: Record<string, string> = {
  publico_interno: "Público interno",
  restringido: "Restringido",
  confidencial: "Confidencial",
};

const ONLY_ONCE = "Una carpeta de Drive solo puede estar vinculada una vez: usá otra carpeta.";

const ALREADY_LINKED_UNNAMED_MESSAGE = `Esa carpeta de Drive ya está vinculada a otra carpeta de la organización. ${ONLY_ONCE}`;

// Sin respuesta, el vínculo pudo haberse guardado: MUST NOT decir que no.
const TIMEOUT_MESSAGE =
  "No pudimos confirmar si el enlace se guardó. Revisá la carpeta antes de volver a intentar.";

const GENERIC_MESSAGE = "No se pudo vincular la carpeta. Intentá de nuevo.";

type LinkProblem = {
  type?: unknown;
  code?: unknown;
  linked_area_name?: unknown;
  linked_sensitivity?: unknown;
};

function isDriveLinkRejectedCode(value: unknown): value is DriveLinkRejectedCode {
  return (
    typeof value === "string" && (DRIVE_LINK_REJECTED_CODES as readonly string[]).includes(value)
  );
}

function alreadyLinkedMessage(problem: LinkProblem): string {
  const areaName = problem.linked_area_name;
  const sensitivity = problem.linked_sensitivity;
  const label =
    typeof sensitivity === "string" && Object.hasOwn(SENSITIVITY_LABELS, sensitivity)
      ? SENSITIVITY_LABELS[sensitivity]
      : undefined;
  if (typeof areaName === "string" && areaName.length > 0 && label !== undefined) {
    return `Esa carpeta de Drive ya está vinculada a ${areaName} — ${label}. ${ONLY_ONCE}`;
  }
  return ALREADY_LINKED_UNNAMED_MESSAGE;
}

/**
 * @param fallback The generic copy of the calling surface: "vincular" in
 *   `LinkFolderModal`, "actualizar el enlace" in `EditFolderModal`.
 */
export function driveLinkErrorMessage(error: unknown, fallback: string = GENERIC_MESSAGE): string {
  const shape = error as { timeout?: boolean; problem?: LinkProblem | null } | null;

  if (shape?.timeout === true) return TIMEOUT_MESSAGE;

  const problem = shape?.problem;
  if (problem?.type === DRIVE_FOLDER_ALREADY_LINKED_TYPE) return alreadyLinkedMessage(problem);

  if (problem?.type === DRIVE_LINK_REJECTED_TYPE && isDriveLinkRejectedCode(problem.code)) {
    return DRIVE_LINK_REJECTED_MESSAGES[problem.code];
  }

  return fallback;
}
