/**
 * modules.test.ts — WU-4 (Fase 4)
 *
 * Pure logic, no React render. `visibleModules` is the single selector consumed by BOTH
 * the sidebar and the home cards (design.md Decision 4) — one permission table, one
 * selector, so the two surfaces can never disagree.
 *
 * Spec requirement: module-visibility-role-scoped
 */

import { describe, it, expect } from "vitest";
import { MODULE_REGISTRY, visibleModules } from "@/lib/navigation/modules";
import type { Claims } from "@/types/api";

function makeClaims(overrides: Partial<Claims> = {}): Claims {
  return {
    sub: "u-1",
    org_id: "org-1",
    jti: "jti-xyz",
    exp: 9999999999,
    ...overrides,
  };
}

describe("MODULE_REGISTRY", () => {
  it("declara exactamente los dos modulos, y ninguno exige una capacidad", () => {
    expect(MODULE_REGISTRY).toHaveLength(2);
    for (const mod of MODULE_REGISTRY) {
      // PR2b: era `"READ"`, el peldano mas bajo de la escalera retirada.
      // `null` dice lo mismo en el vocabulario nuevo y dice algo mas honesto:
      // leer contenido no es una capacidad, es la AUSENCIA de una.
      expect(mod.requires).toBeNull();
    }
    expect(MODULE_REGISTRY.map((m) => m.id).sort()).toEqual([
      "project-assistant",
      "support-agent",
    ]);
  });

  // B.7 (figma-migration-ledger.json, batch B "Asistente de Proyecto"): batch #1
  // pointed BOTH modules at /chat (decisión zanjada 7) because per-module routing
  // hadn't landed yet. This test replaces the old batch #1 assertion ("both...
  // pointing to /chat") now that project-assistant gets its own route — that is
  // exactly what resolves the double module-highlight declared deviation
  // (CHANGELOG.md:39, chat-module-rail-double-highlight-declared-deviation):
  // AppNav.tsx's `isCurrentPage` exclusivity guard only suppresses `aria-current`
  // when activePath matches more than one item; giving project-assistant a
  // distinct href removes the collision at the source instead of masking it.
  it("test_project_assistant_has_its_own_route_distinct_from_support_agent (B.7)", () => {
    const supportAgent = MODULE_REGISTRY.find((m) => m.id === "support-agent");
    const projectAssistant = MODULE_REGISTRY.find((m) => m.id === "project-assistant");
    expect(supportAgent?.href).toBe("/chat");
    expect(projectAssistant?.href).toBe("/project-assistant");
    expect(projectAssistant?.href).not.toBe(supportAgent?.href);
  });
});

describe("visibleModules", () => {
  it("sin sesion NO muestra nada — fail closed", () => {
    // Es la unica condicion que sigue ocultando los dos modulos, y sigue siendo
    // importante: la alternativa —"visible por default cuando no se sabe"— es la
    // que dibuja tarjetas antes de que `GET /me` conteste.
    expect(visibleModules(MODULE_REGISTRY, null)).toEqual([]);
  });

  it("con sesion muestra los dos modulos, sin importar los permisos del sujeto", () => {
    // PR2b: `visibleModules` recorria `claims.project_ids` preguntando por cada
    // coleccion (`canDoAnywhere`). Ese barrido existia para el problema que
    // `inicio` tenia —no hay proyecto activo, asi que `useCan(action, activeProjectId)`
    // negaba todo y las tarjetas desaparecian— y el problema desaparecio con su
    // causa: el permiso nombrado NO es por coleccion.
    //
    // Los dos modulos declaran `requires: null`, asi que lo que los habilita es
    // tener sesion. Se prueba con el sujeto MAS pobre que puede existir —cero
    // permisos de plataforma— porque es el caso que la version vieja habria
    // ocultado por falta de un rol reconocido.
    const sinPermisos = makeClaims({
      is_admin: false,
      platform_permissions: [],
      admin_permissions: [],
    });
    expect(visibleModules(MODULE_REGISTRY, sinPermisos)).toEqual(MODULE_REGISTRY);
  });

  it("un modulo que SI exige una capacidad se filtra por ella", () => {
    // El mecanismo tiene que seguir funcionando para los modulos futuros, y sin
    // este caso el test de arriba se satisface tambien con un `visibleModules`
    // que devuelve el registry entero sin mirar nada. Se usa un registry LOCAL
    // en vez de tocar el real: el real declara `null` en los dos, y forzarlo a
    // declarar una capacidad para hacer testeable el filtro seria cambiar el
    // producto para acomodar el test.
    const gated = [{ ...MODULE_REGISTRY[0], requires: "crear_proyectos" as const }];

    const conPermiso = makeClaims({
      is_admin: false,
      platform_permissions: ["crear_proyectos"],
    });
    expect(visibleModules(gated, conPermiso)).toEqual(gated);

    const sinPermiso = makeClaims({ is_admin: false, platform_permissions: [] });
    expect(visibleModules(gated, sinPermiso)).toEqual([]);
  });
});
