/**
 * useCan.test.ts — `canDo` / `isAdminSubject`, lógica pura sin React.
 *
 * REESCRITO en PR2b (unidad 2b.5). El archivo anterior recorría la matriz
 * `rol × acción` que `useCan` espejaba a mano; esa tabla se retiró y con ella
 * el sujeto de cada uno de esos casos.
 *
 * Traza a spec `rbac-authorization` §autorizacion-por-sujeto-y-permiso-nombrado
 * y a `level-access-grants` §gating-transversal-permiso-apagado-accion-ausente.
 */

import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { canDo, isAdminSubject } from "@/lib/auth/useCan";
import type { PermissionKey } from "@/lib/auth/useCan";
import type { Claims } from "@/types/api";

const PLATFORM_KEYS: PermissionKey[] = [
  "crear_proyectos",
  "compartir_conversaciones",
  "gestionar_fuentes_propias",
  "marcar_no_relevante",
  "ver_consumo",
];

const ADMIN_KEYS: PermissionKey[] = [
  "crear_editar_eliminar_areas",
  "vincular_carpetas_drive",
  "crear_editar_subareas",
  "configurar_roles_y_permisos",
  "crear_editar_desactivar_usuarios",
  "asignar_area_subarea_nivel",
];

function member(platform: PermissionKey[] = []): Claims {
  return {
    sub: "user-1",
    org_id: "org-1",
    jti: "jti-1",
    exp: 9999999999,
    is_admin: false,
    platform_permissions: platform,
    admin_permissions: [],
  };
}

function admin(adminPerms: PermissionKey[] = ADMIN_KEYS): Claims {
  return {
    sub: "admin-1",
    org_id: "org-1",
    jti: "jti-2",
    exp: 9999999999,
    is_admin: true,
    platform_permissions: [],
    admin_permissions: adminPerms,
  };
}

describe("canDo — fail-closed y disperso", () => {
  it("sin claims deniega todo", () => {
    for (const key of [...PLATFORM_KEYS, ...ADMIN_KEYS]) {
      expect(canDo(key, null)).toBe(false);
    }
  });

  it("test_use_can_does_not_infer_permissions: un permiso NO implica ningún otro", () => {
    // El test que la unidad 2b.5 nombra. La tabla vieja era una escalera: con
    // `analyst` (WRITE) el hook devolvía `true` también para READ, porque el
    // tier alto contenía al bajo. Acá, con UNO concedido, los otros cuatro dan
    // `false` — no hay nada de dónde inferirlos.
    const claims = member(["compartir_conversaciones"]);
    expect(canDo("compartir_conversaciones", claims)).toBe(true);
    const others = PLATFORM_KEYS.filter((k) => k !== "compartir_conversaciones");
    expect(others).toHaveLength(4);
    for (const key of others) {
      expect(canDo(key, claims)).toBe(false);
    }
  });

  it("ausencia de la clave = denegado, no default permisivo", () => {
    const claims = member([]);
    for (const key of PLATFORM_KEYS) {
      expect(canDo(key, claims)).toBe(false);
    }
  });

  it("un conjunto ausente (api vieja) se trata como vacío, no como permisivo", () => {
    // `platform_permissions` es opcional en `Claims` para que un frontend nuevo
    // contra una api vieja no rompa la validación de sesión. El default MUST ser
    // vacío: `undefined ?? []` y no "si no vino, dejalo pasar".
    const claims: Claims = {
      sub: "u",
      org_id: "o",
      jti: "j",
      exp: 1,
      is_admin: false,
    };
    for (const key of PLATFORM_KEYS) {
      expect(canDo(key, claims)).toBe(false);
    }
  });
});

describe("canDo — los dos ejes son DISJUNTOS", () => {
  it("el sujeto Admin NO obtiene permisos de plataforma por serlo", () => {
    // La tupla de plataforma va POBLADA a propósito: es el estado que la base no
    // produce hoy (un Admin no tiene Nivel, así que no tiene filas de
    // plataforma), y por eso hay que probarlo. Si mañana un Admin gana un Nivel,
    // esta propiedad tiene que seguir en pie.
    const claims: Claims = { ...admin(), platform_permissions: PLATFORM_KEYS };
    for (const key of PLATFORM_KEYS) {
      expect(canDo(key, claims)).toBe(false);
    }
  });

  it("un sujeto Área+Nivel NO obtiene permisos de administración", () => {
    const claims: Claims = { ...member(), admin_permissions: ADMIN_KEYS };
    for (const key of ADMIN_KEYS) {
      expect(canDo(key, claims)).toBe(false);
    }
  });

  it("el Admin SÍ tiene los suyos — el positivo que hace falsificables a los dos de arriba", () => {
    const claims = admin();
    for (const key of ADMIN_KEYS) {
      expect(canDo(key, claims)).toBe(true);
    }
  });

  it("un Admin al que le falta ESA clave es denegado", () => {
    const claims = admin(["configurar_roles_y_permisos"]);
    expect(canDo("configurar_roles_y_permisos", claims)).toBe(true);
    expect(canDo("crear_editar_desactivar_usuarios", claims)).toBe(false);
  });
});

describe("isAdminSubject", () => {
  it("distingue el sujeto Admin de un Miembro con todos los permisos", () => {
    expect(isAdminSubject(admin())).toBe(true);
    expect(isAdminSubject(member(PLATFORM_KEYS))).toBe(false);
    expect(isAdminSubject(null)).toBe(false);
  });
});

describe("test_frontend_has_no_local_permission_table", () => {
  it("`useCan.ts` no declara ninguna tabla que mapee sujeto -> permisos", () => {
    // El test que la unidad 2b.5 nombra, y es un guard de FUENTE porque el
    // defecto que previene no es observable desde el comportamiento: una tabla
    // local recién copiada del backend da las MISMAS respuestas que el
    // conjunto resuelto. Lo que la vuelve un defecto es que puede DIVERGIR
    // después, y para entonces ningún test de comportamiento la distingue.
    const raw = fs.readFileSync(
      path.join(process.cwd(), "lib", "auth", "useCan.ts"),
      "utf-8"
    );
    // SIN COMENTARIOS, y no es un detalle: el docstring del modulo CITA
    // `Record<string, Set<Action>>` y los cinco nombres de rol para explicar
    // que se retiraron. Un guard sobre el archivo entero se dispara con su
    // propia explicacion — que es la peor forma de falso positivo, porque
    // castiga documentar la decision. Se miran solo las lineas de codigo.
    const source = raw
      .replace(/\/\*[\s\S]*?\*\//g, "")
      .split("\n")
      .filter((line) => !line.trim().startsWith("//"))
      .join("\n");
    // Los nombres de los 5 roles retirados: si alguno reaparece como CLAVE de
    // un objeto o de un Set, volvio la tabla.
    for (const role of ["org_admin", "project_manager", "analyst", "qa", "viewer"]) {
      expect(source).not.toContain(`${role}:`);
      expect(source).not.toContain(`"${role}"`);
    }
    // Y ninguna estructura que mapee UN SUJETO a un conjunto de permisos. Se
    // busca la FORMA y no el nombre viejo, para que renombrar la tabla no
    // esquive el guard: un `Record<...>` cuyo valor sea un `Set` o un array de
    // permisos es la tabla, se llame como se llame.
    expect(source).not.toMatch(/Record<[^>]*Set</);
    expect(source).not.toMatch(/Record<[^>]*(Action|Permission)\[\]/);
    // `ADMIN_PERMISSIONS` SI existe y es legitimo: es el CATALOGO de los 6, o
    // sea a que EJE pertenece cada clave — no que sujeto tiene que permiso. La
    // diferencia es la que separa "traducir un nombre" de "decidir un acceso",
    // y por eso el guard busca `Record<...>` y no la palabra PERMISSIONS.
    expect(source).toContain("ADMIN_PERMISSIONS");
  });
});
