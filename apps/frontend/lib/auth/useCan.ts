/**
 * useCan.ts — gating de UI por PERMISO NOMBRADO.
 *
 * Doble defensa (AD-B6-4): el frontend esconde controles, el backend es la
 * autoridad. Lo que cambia en PR2b es de dónde sale la decisión del frontend.
 *
 * LA TABLA LOCAL DE PERMISOS SE RETIRÓ, Y ERA EL PUNTO
 * ------------------------------------------------------
 * Este módulo tenía un `ROLE_PERMISSIONS: Record<string, Set<Action>>` que
 * ESPEJABA a mano la matriz `rol × acción` de `application/services/rbac.py`.
 * Dos problemas, y el segundo es el que lo condena:
 *
 * 1. Era una escalera monótona (`org_admin ⊇ project_manager ⊇ analyst/qa ⊇
 *    viewer`), o sea la derivación por jerarquía que el modelo nuevo prohíbe:
 *    los 11 permisos son booleanos INDEPENDIENTES sin orden entre ellos
 *    (§3 del requerimiento, `level-access-grants`).
 * 2. Era una SEGUNDA fuente de verdad. Una tabla copiada a mano divergía del
 *    backend en silencio, y la forma de la divergencia es la peor: un control
 *    que la UI dibuja y el endpoint rechaza con 403, o —peor— uno que la UI
 *    esconde aunque el usuario tenga el permiso, que se reporta como "no
 *    funciona" y nadie encuentra por qué.
 *
 * Ahora no hay tabla: `GET /me` devuelve los `permission_key` YA RESUELTOS
 * (`platform_permissions`, `admin_permissions`), resueltos en Postgres por
 * request (ADR-038). `useCan` sólo pregunta si la clave está en el conjunto.
 * `test_frontend_has_no_local_permission_table` lo asevera sobre el AST de este
 * archivo, así que la tabla no puede volver por descuido.
 *
 * QUÉ NO PUEDE DECIDIR ESTE MÓDULO, Y ESTÁ BIEN
 * -----------------------------------------------
 * El acceso a UNA colección concreta. El conjunto `collection_ids` NO viaja en
 * `/me` (design D7): existe en el backend y es lo que filtra el retrieval, pero
 * el frontend no lo recibe. Por eso `useCan` ya no toma un `projectId`: la
 * pertenencia de una colección al conjunto del sujeto es una decisión que sólo
 * el backend puede tomar, y fingir tomarla acá era exactamente el paso 1 de la
 * función vieja.
 */

import { useStore } from "zustand";
import { authStore } from "@/stores/authStore";
import type { Claims } from "@/types/api";

/**
 * Un `permission_key` de los 11 del requerimiento.
 *
 * Tipado como unión de literales y NO como `string`: un typo en un call site
 * (`"gestionar_fuentes_propia"`) devolvería `false` para siempre y esconderÍa
 * el control sin que nada falle. Con la unión, el typecheck lo caza.
 *
 * Espeja `domain/value_objects/access.py`. Es la ÚNICA duplicación que queda
 * —los NOMBRES, no la lógica— y es inevitable: el frontend necesita nombrar el
 * permiso que pide. `test_use_can_permission_keys_match_the_backend_catalog`
 * compara las dos listas.
 */
export type PlatformPermission =
  | "crear_proyectos"
  | "compartir_conversaciones"
  // Reserved, no effect (admin-acceso-completo-y-shell D7): sources are Admin-only.
  | "gestionar_fuentes_propias"
  | "marcar_no_relevante"
  | "ver_consumo";

export type AdminPermission =
  | "crear_editar_eliminar_areas"
  | "vincular_carpetas_drive"
  | "crear_editar_subareas"
  | "configurar_roles_y_permisos"
  | "crear_editar_desactivar_usuarios"
  | "asignar_area_subarea_nivel";

export type PermissionKey = PlatformPermission | AdminPermission;

/** Los 6 de administración, para repartir por eje sin inferir por prefijo. */
const ADMIN_PERMISSIONS: ReadonlySet<string> = new Set<AdminPermission>([
  "crear_editar_eliminar_areas",
  "vincular_carpetas_drive",
  "crear_editar_subareas",
  "configurar_roles_y_permisos",
  "crear_editar_desactivar_usuarios",
  "asignar_area_subarea_nivel",
]);

/**
 * Lógica pura: ¿el sujeto tiene concedido `permission`?
 *
 * Exportada aparte para poder testearla sin renderizar React.
 *
 * Las tres propiedades del requirement, en el orden en que se aplican:
 *
 * 1. **Sujetos disjuntos.** Un permiso de administración sólo lo puede tener el
 *    sujeto Admin; uno de plataforma, sólo un sujeto Área+Nivel. Se chequea
 *    contra `is_admin`, no contra "que la clave esté en la tupla": si el día que
 *    un Admin tenga Nivel el backend le poblara los dos conjuntos, esta guarda
 *    sigue en pie. Espeja `is_permission_granted` del backend.
 * 2. **Dispersa y fail-closed.** Sin claims, o sin la clave en el conjunto,
 *    `false`. No hay default permisivo ni atajo por condición de administrador.
 * 3. **Sin jerarquía.** No hay ninguna comparación entre claves en esta función.
 */
export function canDo(permission: PermissionKey, claims: Claims | null): boolean {
  if (!claims) return false;
  const isAdmin = claims.is_admin === true;
  if (ADMIN_PERMISSIONS.has(permission)) {
    return isAdmin && (claims.admin_permissions ?? []).includes(permission);
  }
  return !isAdmin && (claims.platform_permissions ?? []).includes(permission);
}

/**
 * ¿El sujeto es el ADMIN?
 *
 * Para los controles que el backend gatea con `require_admin_subject()` — el
 * hueco declarado del modelo nuevo, donde NINGUNO de los 11 permisos nombra la
 * operación (borrar una fuente ajena, generar documentos, validar casos). Ver
 * `RbacService.authorize_admin_subject`.
 *
 * Es una función SEPARADA y no un `canDo("<algo>")` con una clave inventada: una
 * clave que el catálogo no tiene sería una mentira que el typecheck no puede
 * cazar, y además haría parecer que existe un permiso concedible.
 */
export function isAdminSubject(claims: Claims | null): boolean {
  return claims?.is_admin === true;
}

/**
 * useCan(permission) -> boolean
 *
 * Lee los permisos ya resueltos de `authStore.claims`. `false` si no hay sesión.
 *
 * PR2b: la firma perdió el `projectId`. No es una simplificación — es que la
 * pertenencia de una colección al conjunto del sujeto NO es decidible en el
 * frontend (el conjunto no viaja, design D7), así que el parámetro sólo podía
 * dar una respuesta inventada.
 */
export function useCan(permission: PermissionKey): boolean {
  const claims = useStore(authStore, (s) => s.claims);
  return canDo(permission, claims);
}

/** Hook para el sujeto Admin — ver `isAdminSubject`. */
export function useIsAdminSubject(): boolean {
  const claims = useStore(authStore, (s) => s.claims);
  return isAdminSubject(claims);
}
