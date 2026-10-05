/**
 * canCreatePersonalProject.test.ts — the ACTION predicate behind "Nuevo proyecto".
 *
 * Spec: personal-projects §crear-proyecto-nace-personal-y-esta-gateado-por-permiso
 * (MODIFIED by sesion-multipestana-y-proyectos-admin, design D6).
 *   Scenario: el predicado del frontend combina permiso y sujeto Admin con OR
 *     _Verificación vitest:_ `test_can_create_personal_project_is_permission_or_admin`
 *
 * The four subjects are chosen so that each wrong shape of the predicate fails a
 * DIFFERENT row: `&&` instead of `||` loses the Member with the key, `canDo` alone
 * loses the Admin, `isAdminSubject` alone loses the Member with the key, and a
 * default-permissive predicate gains the Member without it or `null`.
 */

import { describe, it, expect, beforeEach } from "vitest";
import { renderHook } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { canDo } from "@/lib/auth/useCan";
import {
  canCreatePersonalProject,
  useCanCreatePersonalProject,
} from "@/lib/auth/canCreatePersonalProject";
import type { Claims } from "@/types/api";

const BASE = { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 };

const MEMBER_WITH_KEY: Claims = {
  ...BASE,
  is_admin: false,
  platform_permissions: ["crear_proyectos"],
  admin_permissions: [],
};

const MEMBER_WITHOUT_KEY: Claims = {
  ...BASE,
  is_admin: false,
  platform_permissions: ["compartir_conversaciones"],
  admin_permissions: [],
};

/** An Admin with every admin key and NO platform key — what `GET /me` returns for one. */
const ADMIN: Claims = {
  ...BASE,
  is_admin: true,
  platform_permissions: [],
  admin_permissions: ["crear_editar_eliminar_areas", "configurar_roles_y_permisos"],
};

beforeEach(() => {
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

describe("canCreatePersonalProject", () => {
  it("test_can_create_personal_project_is_permission_or_admin", () => {
    expect(canCreatePersonalProject(MEMBER_WITH_KEY)).toBe(true);
    expect(canCreatePersonalProject(MEMBER_WITHOUT_KEY)).toBe(false);
    expect(canCreatePersonalProject(ADMIN)).toBe(true);
    expect(canCreatePersonalProject(null)).toBe(false);

    // The exception is LOCAL to this action: the Admin still holds no platform
    // permission, so `canDo` keeps answering `false` for it.
    expect(canDo("crear_proyectos", ADMIN)).toBe(false);
  });

  it("the hook reads the same predicate off the store's claims", () => {
    const { result, rerender } = renderHook(() => useCanCreatePersonalProject());
    expect(result.current).toBe(false);

    authStore.setState({ accessToken: "tok", status: "authed", claims: ADMIN });
    rerender();
    expect(result.current).toBe(true);

    authStore.setState({ claims: MEMBER_WITHOUT_KEY });
    rerender();
    expect(result.current).toBe(false);

    authStore.setState({ claims: MEMBER_WITH_KEY });
    rerender();
    expect(result.current).toBe(true);
  });
});
