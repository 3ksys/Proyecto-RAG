/**
 * areaDeleteErrors.ts — el texto que ve quien intenta eliminar un Área y no
 * puede (areas-eliminar-y-ordenar, unidad F1).
 *
 * Puro y total: cualquier entrada, incluida `null`, devuelve un texto.
 *
 * QUÉ SE LEE, Y CÓMO
 * -------------------
 * `status`, `problem.code` y la marca `timeout` se leen ESTRUCTURALMENTE, sin
 * importar `ApiError`/`ApiTimeoutError` de `lib/api/client.ts` — mismo idioma
 * que `AreasList.tsx`/`AreaDetail.tsx`. El `detail` del 409 es un texto fijo en
 * inglés pensado para logs y clientes de API: NUNCA se muestra.
 *
 * UN TEXTO POR MOTIVO, Y EL FALLBACK ES `en_uso`
 * -----------------------------------------------
 * Un `code` ausente, que no es string, o que este cliente no conoce (un motivo
 * que el backend agregó después) cae en el texto de `en_uso`: sigue siendo un
 * 409, o sea que el servidor rechazó el borrado y no se borró nada.
 *
 * EL TIEMPO AGOTADO NO AFIRMA NADA
 * ---------------------------------
 * Sin respuesta, el borrado pudo haber ocurrido. El texto dice que no se pudo
 * confirmar y MUST NOT decir que no se eliminó.
 *
 * Spec: areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo.
 */

import type { AreaInUseCode } from "@/types/api";

/** Los nueve valores del conjunto cerrado, en el orden de prioridad del backend. */
export const AREA_IN_USE_CODES: readonly AreaInUseCode[] = [
  "usuario_asignado",
  "acceso_propio",
  "acceso_cruzado",
  "subarea_con_usuarios",
  "carpeta_drive",
  "documentos",
  "sincronizacion",
  "conversaciones",
  "en_uso",
];

const AREA_IN_USE_MESSAGES: Record<AreaInUseCode, string> = {
  usuario_asignado:
    "No se puede eliminar: hay usuarios asignados a un Nivel de esta área. " +
    "Reasignalos a otra área y volvé a intentar.",
  acceso_propio:
    "No se puede eliminar: un Nivel de esta área tiene accesos configurados, sobre esta u otras áreas. " +
    "Quitalos desde Roles y permisos y volvé a intentar.",
  acceso_cruzado:
    "No se puede eliminar: otra área tiene acceso configurado a esta área. " +
    "Quitá ese acceso desde Roles y permisos y volvé a intentar.",
  subarea_con_usuarios:
    "No se puede eliminar: una subárea de esta área tiene usuarios. " +
    "Reasignalos y volvé a intentar.",
  carpeta_drive:
    "No se puede eliminar: el área tiene una carpeta vinculada con Google Drive, " +
    "y un área con carpetas vinculadas se conserva.",
  documentos:
    "No se puede eliminar: el área tiene o tuvo documentos cargados en sus carpetas, " +
    "y se conserva aunque esos documentos se hayan eliminado.",
  sincronizacion:
    "No se puede eliminar: las carpetas de esta área tienen historial de sincronización " +
    "con Google Drive, y ese historial se conserva.",
  conversaciones:
    "No se puede eliminar: hay conversaciones en esta área, tuyas o de otras personas.",
  en_uso: "No se puede eliminar: el área está vinculada con otros datos.",
};

const TIMEOUT_MESSAGE =
  "No pudimos confirmar si el área se eliminó. Estamos actualizando su información; " +
  "revisá la lista antes de volver a intentar.";

const GENERIC_MESSAGE = "No se pudo eliminar el área. Intentá de nuevo más tarde.";

function isAreaInUseCode(value: unknown): value is AreaInUseCode {
  return typeof value === "string" && (AREA_IN_USE_CODES as readonly string[]).includes(value);
}

export function areaDeleteErrorMessage(error: unknown): string {
  const shape = error as {
    status?: number;
    timeout?: boolean;
    problem?: { code?: unknown } | null;
  } | null;

  if (shape?.timeout === true) return TIMEOUT_MESSAGE;

  if (shape?.status === 409) {
    const code = shape.problem?.code;
    return AREA_IN_USE_MESSAGES[isAreaInUseCode(code) ? code : "en_uso"];
  }

  return GENERIC_MESSAGE;
}
