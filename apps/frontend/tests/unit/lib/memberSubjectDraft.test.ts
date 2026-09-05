/**
 * memberSubjectDraft.test.ts — Strict TDD (RED first).
 *
 * PR3b. El borrador del sujeto de Miembro que los dos formularios manejan —el
 * alta y la asignación— y las TRES reglas del backend escritas UNA vez del lado
 * del cliente.
 *
 * POR QUÉ ESTAS REGLAS SE REPITEN ACÁ Y NO ES DUPLICACIÓN OCIOSA
 * --------------------------------------------------------------
 * El backend las valida y responde 422; eso no se toca. Lo que este módulo
 * agrega es que **la UI no permita ARMAR** la disyunción inválida, que es
 * distinto de que el servidor la rechace: un formulario que deja mandar
 * "Área sin Nivel" y contesta 422 le enseña al usuario que el sistema está
 * roto. Y el 422 en cuestión no es cosmético — un usuario con Área y sin Nivel
 * no tendría NINGÚN grant posible, porque `level_area_access` está keyeada por
 * `(área, nivel)`.
 *
 * Es el objetivo de mutación de esta unidad: cambiar un `&&` por un `||` o
 * invertir un centinela deja el botón habilitado exactamente cuando no debería.
 */

import { describe, it, expect } from "vitest";
import {
  EMPTY_MEMBER_SUBJECT_DRAFT,
  isMemberSubjectDraftComplete,
  memberSubjectDraftProblem,
  toSubjectPayload,
  withArea,
} from "@/lib/users/memberSubjectDraft";
import type { MemberSubjectDraft } from "@/lib/users/memberSubjectDraft";

function draft(overrides: Partial<MemberSubjectDraft> = {}): MemberSubjectDraft {
  return { ...EMPTY_MEMBER_SUBJECT_DRAFT, ...overrides };
}

describe("memberSubjectDraftProblem — las tres reglas del backend", () => {
  it("test_draft_problem_is_null_when_nothing_is_chosen: el sujeto es OPCIONAL", () => {
    // La rama "o ninguno" del par. Es válida a propósito: el
    // auto-aprovisionamiento no obliga a asignar Área, así que la creación
    // tampoco (divergencia declarada de UC-R1, que los pedía obligatorios).
    expect(memberSubjectDraftProblem(EMPTY_MEMBER_SUBJECT_DRAFT)).toBeNull();
    expect(isMemberSubjectDraftComplete(EMPTY_MEMBER_SUBJECT_DRAFT)).toBe(true);
  });

  it("test_draft_problem_is_null_for_the_complete_pair", () => {
    expect(memberSubjectDraftProblem(draft({ areaId: "a", levelId: "l" }))).toBeNull();
  });

  it("test_draft_problem_is_null_for_the_pair_plus_an_optional_subarea", () => {
    expect(
      memberSubjectDraftProblem(draft({ areaId: "a", levelId: "l", subareaId: "s" }))
    ).toBeNull();
  });

  it("test_draft_problem_names_the_missing_level_for_an_area_alone", () => {
    expect(memberSubjectDraftProblem(draft({ areaId: "a" }))).toBe("missing-level");
    expect(isMemberSubjectDraftComplete(draft({ areaId: "a" }))).toBe(false);
  });

  it("test_draft_problem_names_the_missing_area_for_a_level_alone", () => {
    expect(memberSubjectDraftProblem(draft({ levelId: "l" }))).toBe("missing-area");
  });

  it("test_draft_problem_rejects_a_subarea_without_the_pair: opcional es 'se puede omitir', no 'se puede mandar sola'", () => {
    // Una fila con Sub-área y sin Nivel DERIVA un Área en `GET /users`
    // (`COALESCE(lv.area_id, sa.area_id)`), así que la pantalla mostraría el
    // nombre de un Área para alguien que no tiene ni un grant.
    expect(memberSubjectDraftProblem(draft({ subareaId: "s" }))).toBe("subarea-without-pair");
    expect(memberSubjectDraftProblem(draft({ areaId: "a", subareaId: "s" }))).toBe(
      "missing-level"
    );
  });

  it("test_draft_problem_treats_whitespace_as_absent: un select vacío no es una elección", () => {
    expect(memberSubjectDraftProblem(draft({ areaId: "   " }))).toBeNull();
  });
});

describe("toSubjectPayload — el cable no lleva cadenas vacías", () => {
  it("test_payload_maps_an_empty_draft_to_three_nulls", () => {
    // `""` es el valor del `<option>` placeholder de un `<select>`; mandarlo al
    // servidor sería un id inexistente y un 422 `unknown area or level`. El
    // cuerpo vacío es además el que RETIRA el sujeto en el PATCH, así que la
    // diferencia entre `null` y `""` es funcional, no cosmética.
    expect(toSubjectPayload(EMPTY_MEMBER_SUBJECT_DRAFT)).toEqual({
      area_id: null,
      subarea_id: null,
      level_id: null,
    });
  });

  it("test_payload_maps_the_pair_and_omits_an_unchosen_subarea", () => {
    expect(toSubjectPayload(draft({ areaId: "a", levelId: "l" }))).toEqual({
      area_id: "a",
      subarea_id: null,
      level_id: "l",
    });
  });

  it("test_payload_carries_the_subarea_when_chosen", () => {
    expect(toSubjectPayload(draft({ areaId: "a", levelId: "l", subareaId: "s" }))).toEqual({
      area_id: "a",
      subarea_id: "s",
      level_id: "l",
    });
  });
});

describe("withArea — cambiar de Área LIMPIA el Nivel y la Sub-área", () => {
  it("test_with_area_clears_the_level_and_the_subarea", () => {
    // La incoherencia cross-área es la que NINGUNA constraint cubre:
    // `area_levels` y `subareas` apuntan a `areas` por separado, así que el
    // Nivel 2 de Tecnología con la Sub-área de Marketing satisface las dos FKs
    // compuestas y sólo el handler lo rechaza. Conservar los ids al cambiar de
    // Área haría que el formulario ARME ese cuerpo, que es justo lo que esta
    // unidad tiene que volver inexpresable.
    const previous = draft({ areaId: "a-tech", levelId: "l-tech-2", subareaId: "s-tech" });
    expect(withArea(previous, "a-mkt")).toEqual({
      areaId: "a-mkt",
      levelId: "",
      subareaId: "",
    });
  });

  it("test_with_area_clears_everything_when_the_area_is_unset", () => {
    const previous = draft({ areaId: "a-tech", levelId: "l-tech-2", subareaId: "s-tech" });
    expect(withArea(previous, "")).toEqual(EMPTY_MEMBER_SUBJECT_DRAFT);
  });

  it("test_with_area_keeps_the_children_when_the_area_did_not_change: reelegir la misma Área no borra el trabajo", () => {
    const previous = draft({ areaId: "a-tech", levelId: "l-tech-2", subareaId: "s-tech" });
    expect(withArea(previous, "a-tech")).toEqual(previous);
  });
});
