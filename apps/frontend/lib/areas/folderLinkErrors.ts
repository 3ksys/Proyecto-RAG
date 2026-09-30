/**
 * folderLinkErrors.ts — el texto que ve quien intenta vincular una carpeta y no
 * puede (vincular-carpeta-mensaje-de-duplicado).
 *
 * Puro y total: cualquier entrada, incluida `null`, devuelve un texto. Lo usa
 * `AreaDetail.tsx` para los dos modales que comparten `useLinkFolder()`
 * ("Vincular carpeta" y "Editar carpeta").
 *
 * SE MAPEA POR `type`, NUNCA POR `detail` NI POR `status`
 * ---------------------------------------------------------
 * El 409 de carpeta de Drive duplicada trae
 * `type: "https://mobeats.io/problems/drive-folder-already-linked"` y, cuando el
 * backend pudo ubicarla, los miembros de extensión `linked_area_name` y
 * `linked_sensitivity`. El `detail` es un texto fijo en inglés para logs y
 * clientes de API: nunca se muestra ni se compara. Un 409 con otro `type` es
 * otro conflicto y conserva el texto genérico.
 *
 * `type` y `problem` se leen ESTRUCTURALMENTE, sin importar `ApiError` de
 * `lib/api/client.ts` — mismo idioma que `areaDeleteErrors.ts`.
 *
 * NO HAY "DESVINCULAR"
 * ---------------------
 * No existe una acción para desvincular una carpeta (deuda declarada del
 * cambio), así que el texto no la sugiere: dice la causa y que se use otra
 * carpeta. Reintentar nunca funciona, por eso tampoco dice "intentá de nuevo".
 *
 * Si el backend no pudo ubicar la otra carpeta (una carrera), o manda una
 * sensibilidad que este cliente no conoce, se muestra la versión sin nombre.
 *
 * Spec: api-endpoints §put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada.
 */

/**
 * Los mismos textos que `LEVEL_LABELS` de `components/atoms/LevelLabel.tsx`.
 * Se repiten acá a propósito: `lib/` no importa de `components/` (ningún módulo
 * de `lib/` lo hace), y este mapa lo fija `folderLinkErrors.test.ts` con los
 * tres textos literales.
 */
const SENSITIVITY_LABELS: Record<string, string> = {
  publico_interno: "Público interno",
  restringido: "Restringido",
  confidencial: "Confidencial",
};

export const DRIVE_FOLDER_ALREADY_LINKED_TYPE =
  "https://mobeats.io/problems/drive-folder-already-linked";

const ONLY_ONCE = "Una carpeta de Drive solo puede estar vinculada una vez: usá otra carpeta.";

const UNNAMED_MESSAGE =
  `Esa carpeta de Drive ya está vinculada a otra carpeta de la organización. ${ONLY_ONCE}`;

const GENERIC_MESSAGE = "No se pudo vincular la carpeta. Intentá de nuevo.";

export function folderLinkErrorMessage(error: unknown): string {
  const shape = error as {
    type?: unknown;
    problem?: { linked_area_name?: unknown; linked_sensitivity?: unknown } | null;
  } | null;

  if (shape?.type !== DRIVE_FOLDER_ALREADY_LINKED_TYPE) return GENERIC_MESSAGE;

  const areaName = shape.problem?.linked_area_name;
  const sensitivity = shape.problem?.linked_sensitivity;
  const label =
    typeof sensitivity === "string" && Object.hasOwn(SENSITIVITY_LABELS, sensitivity)
      ? SENSITIVITY_LABELS[sensitivity]
      : undefined;
  if (typeof areaName === "string" && areaName.length > 0 && label !== undefined) {
    return (
      `Esa carpeta de Drive ya está vinculada a ${areaName} — ${label}. ` +
      ONLY_ONCE
    );
  }
  return UNNAMED_MESSAGE;
}
