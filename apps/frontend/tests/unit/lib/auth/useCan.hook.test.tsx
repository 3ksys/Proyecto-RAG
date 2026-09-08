/**
 * useCan.hook.test.tsx — el wrapper React de `useCan.ts`.
 *
 * Prueba `useCan(permission)` con `renderHook`. Los permisos vienen de
 * `GET /me` (resueltos dentro de `authStore.setSession`), NUNCA del payload del
 * JWT (frontend-auth delta; ADR-038).
 *
 * PR2b (2b.5): el hook perdió el `projectId` y el eje `rol × acción`. La
 * pertenencia de una colección al conjunto del sujeto NO es decidible en el
 * frontend —el conjunto no viaja (design D7)— así que el parámetro sólo podía
 * dar una respuesta inventada.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { renderHook } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { useCan, useIsAdminSubject } from "@/lib/auth/useCan";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { MeResponse } from "@/types/api";

const IDENTITY_JWT = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });

/** Sembrar una sesión con el SUJETO que el test quiere ejercitar. */
async function seedSubject(me: Partial<MeResponse>): Promise<void> {
  const body: MeResponse = {
    org_id: "org-1",
    status: "active",
    // `area_access` no vacío para el sujeto Miembro: el gate de sesión de
    // `authStore` exige que el usuario tenga acceso por alguno de los dos
    // sujetos, y sin esto `setSession` limpiaría la sesión y el hook devolvería
    // `false` por una razón que no es la que el test dice medir.
    area_access: [{ area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"] , is_own_area: false }],
    ...me,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => body })
  );
  await authStore.getState().setSession(IDENTITY_JWT);
}

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useCan hook", () => {
  it("devuelve false sin sesión", () => {
    const { result } = renderHook(() => useCan("gestionar_fuentes_propias"));
    expect(result.current).toBe(false);
  });

  it("devuelve false mientras resuelve — fail closed", () => {
    // El estado `resolving` es el que existe entre "hay token" y "GET /me
    // contestó". Devolver `true` ahí dibujaría controles que el backend puede
    // rechazar un instante después.
    authStore.setState({ accessToken: "tok", claims: null, status: "resolving" });
    const { result } = renderHook(() => useCan("gestionar_fuentes_propias"));
    expect(result.current).toBe(false);
  });

  it("devuelve true con el permiso concedido", async () => {
    // Shares its property with `test_use_can_returns_true_only_for_granted_named_permissions`
    // (`frontend-auth`), junto con el test de abajo: el escenario del spec pide "un permiso
    // concedido retorna true y uno ausente retorna false" para el mismo sujeto, y eso es
    // exactamente lo que este par verifica en conjunto.
    await seedSubject({ is_admin: false, platform_permissions: ["gestionar_fuentes_propias"] });
    const { result } = renderHook(() => useCan("gestionar_fuentes_propias"));
    expect(result.current).toBe(true);
  });

  it("devuelve false para OTRO permiso del mismo sujeto", async () => {
    // El negativo que hace falsificable al positivo de arriba: con el mismo
    // sujeto y la misma sesión, una clave distinta da `false`. Si diera `true`,
    // el hook estaría respondiendo "hay sesión" en vez de "tiene el permiso".
    await seedSubject({ is_admin: false, platform_permissions: ["gestionar_fuentes_propias"] });
    const { result } = renderHook(() => useCan("crear_proyectos"));
    expect(result.current).toBe(false);
  });

  it("un permiso de administración NO se concede a un sujeto Área+Nivel", async () => {
    await seedSubject({ is_admin: false, platform_permissions: ["gestionar_fuentes_propias"] });
    const { result } = renderHook(() => useCan("crear_editar_desactivar_usuarios"));
    expect(result.current).toBe(false);
  });

  it("el sujeto Admin obtiene sus permisos de administración", async () => {
    await seedSubject({
      is_admin: true,
      area_access: [],
      admin_permissions: ["crear_editar_desactivar_usuarios"],
    });
    const { result } = renderHook(() => useCan("crear_editar_desactivar_usuarios"));
    expect(result.current).toBe(true);
  });
});

describe("useIsAdminSubject hook", () => {
  it("distingue el sujeto Admin de un Miembro con permisos", async () => {
    await seedSubject({ is_admin: true, area_access: [], admin_permissions: [] });
    const asAdmin = renderHook(() => useIsAdminSubject());
    expect(asAdmin.result.current).toBe(true);

    authStore.setState({ accessToken: null, claims: null, status: "anon" });
    await seedSubject({
      is_admin: false,
      platform_permissions: ["gestionar_fuentes_propias", "crear_proyectos"],
    });
    const asMember = renderHook(() => useIsAdminSubject());
    expect(asMember.result.current).toBe(false);
  });
});
