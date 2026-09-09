/**
 * roleLabel.test.ts — la etiqueta de lo que ES el usuario.
 *
 * REESCRITO en PR2b (unidad 2b.5). El archivo anterior probaba dos cosas que
 * dejaron de existir a la vez:
 *
 * 1. el mapeo de los 5 valores del enum `Role` a español — el enum se retiró;
 * 2. la semántica PROJECT-SCOPED ("tu rol en el proyecto que estás viendo"),
 *    con su chequeo de membresía espejando a `canDo`.
 *
 * La segunda es la que no tiene traducción, y vale decir por qué: un Nivel es
 * del ÁREA, no de la colección. "Tu rol en este proyecto" no es una frase
 * expresable en el modelo nuevo, así que no hay nada que reapuntar — hay que
 * cambiar la pregunta. La etiqueta pasa a ser el SUJETO.
 *
 * Lo que SÍ sobrevive del archivo viejo, y se conserva a propósito: la
 * propiedad de que la etiqueta NUNCA se inventa. El "Rol: Soporte técnico" del
 * Figma era copy de mock y sigue sin poder renderizarse.
 */

import { describe, it, expect } from "vitest";
import { roleLabel } from "@/lib/auth/roleLabel";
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

describe("roleLabel — el sujeto ADMIN", () => {
  it("etiqueta al Admin como 'Administrador', SIN mirar su Nivel", () => {
    // `users_subject_shape` garantiza que un Admin no tiene Nivel, asi que
    // derivar su etiqueta del Nivel la haria desaparecer justo para la persona
    // que mas necesita saber que es. El chequeo de `is_admin` va PRIMERO.
    const claims = makeClaims({ is_admin: true, level: null });
    expect(roleLabel(claims, null)).toBe("Administrador");
  });

  it("la etiqueta del Admin no depende de la colección activa", () => {
    // La semantica project-scoped murio con el enum: un Nivel es del AREA. Se
    // pasan dos valores distintos de `activeCollectionId` y la etiqueta no cambia.
    const claims = makeClaims({ is_admin: true });
    expect(roleLabel(claims, "p-1")).toBe("Administrador");
    expect(roleLabel(claims, "p-9")).toBe("Administrador");
  });
});

describe("roleLabel — el sujeto Área+Nivel", () => {
  it("etiqueta con el ALIAS del Nivel cuando existe", () => {
    // El alias es el nombre que la organizacion le puso al Nivel
    // (`areas-folders-levels`: sin efecto funcional, pero visible). Gana sobre
    // el numero porque es el vocabulario de la gente, no del schema.
    const claims = makeClaims({
      is_admin: false,
      level: { area_id: "a-1", area_name: "Tecnología", level_number: 2, alias: "Jefatura" },
    });
    expect(roleLabel(claims, null)).toBe("Tecnología — Jefatura");
  });

  it("cae al NÚMERO del Nivel cuando no hay alias", () => {
    const claims = makeClaims({
      is_admin: false,
      level: { area_id: "a-1", area_name: "Tecnología", level_number: 3, alias: null },
    });
    expect(roleLabel(claims, null)).toBe("Tecnología — Nivel 3");
  });

  it("un alias vacío NO se renderiza como etiqueta vacía", () => {
    // El modo de falla que cierra: `alias: ""` es un valor que la base acepta
    // (la columna es `text NULL`, no `NOT NULL` con CHECK de no-vacio), y
    // `alias || fallback` lo trata como ausente. Sin esto, la etiqueta seria
    // "Tecnología — " con el guion colgado.
    const claims = makeClaims({
      is_admin: false,
      level: { area_id: "a-1", area_name: "Tecnología", level_number: 1, alias: "" },
    });
    expect(roleLabel(claims, null)).toBe("Tecnología — Nivel 1");
  });
});

describe("roleLabel — se OMITE en vez de inventarse", () => {
  it("devuelve null sin claims", () => {
    expect(roleLabel(null, "p-1")).toBeNull();
  });

  it("devuelve null para un usuario SIN sujeto asignado todavía", () => {
    // Es el estado normal de un alta self-service: existe, esta activo, y un
    // Admin todavia no le asigno Area ni Nivel. La etiqueta se omite; NO se
    // inventa un "Sin rol", que sonaria a un estado configurado.
    const claims = makeClaims({ is_admin: false, level: null });
    expect(roleLabel(claims, null)).toBeNull();
  });

  it("devuelve null cuando el Nivel no viaja (api vieja)", () => {
    const claims = makeClaims({ is_admin: false });
    expect(roleLabel(claims, "p-1")).toBeNull();
  });
});
