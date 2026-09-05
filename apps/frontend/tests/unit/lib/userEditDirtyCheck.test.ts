/**
 * userEditDirtyCheck.test.ts — Strict TDD (RED first).
 *
 * `hasUnsavedChanges` es el contrato que los frames D.4 (prístino, botón gris) y
 * D.5 (sucio, botón verde) codifican, y sólo se ve diffeando el par: "Guardar
 * cambios" se habilita cuando algo cambió respecto de los valores ORIGINALES.
 * Es el objetivo de mutación de esta unidad: un `!==` invertido o un campo
 * omitido deja el botón en el estado equivocado.
 *
 * PR3b: LOS CAMPOS COMPARADOS CAMBIARON ENTEROS
 * ----------------------------------------------
 * Comparaba `name`/`role`/`active`, y **ninguno de los tres se puede editar por
 * API**: `PATCH /users/{id}` acepta SÓLO Área, Sub-área y Nivel. Su escritura
 * nombra exactamente las dos columnas del sujeto de Miembro y no menciona
 * `is_admin` ni `status`, así que el tipo de sujeto y la activación no pueden
 * cambiar por esta vía ni por accidente. `display_name` tampoco viaja.
 *
 * O sea que el modal anterior tenía tres controles y CERO de ellos tenía
 * endpoint. Ahora compara borradores de sujeto, que es lo único que se persiste.
 */

import { describe, it, expect } from "vitest";
import { hasUnsavedChanges } from "@/lib/users/userEditDirtyCheck";
import { EMPTY_MEMBER_SUBJECT_DRAFT } from "@/lib/users/memberSubjectDraft";
import type { MemberSubjectDraft } from "@/lib/users/memberSubjectDraft";

const ORIGINAL: MemberSubjectDraft = {
  areaId: "a-tech",
  levelId: "l-tech-2",
  subareaId: "s-plataforma",
};

describe("hasUnsavedChanges", () => {
  it("test_identical_drafts_are_not_dirty", () => {
    expect(hasUnsavedChanges(ORIGINAL, { ...ORIGINAL })).toBe(false);
  });

  it("test_a_changed_area_is_dirty", () => {
    expect(hasUnsavedChanges(ORIGINAL, { ...ORIGINAL, areaId: "a-mkt" })).toBe(true);
  });

  it("test_a_changed_level_is_dirty", () => {
    expect(hasUnsavedChanges(ORIGINAL, { ...ORIGINAL, levelId: "l-tech-1" })).toBe(true);
  });

  it("test_a_changed_subarea_is_dirty: informativa no es lo mismo que ignorada", () => {
    // La Sub-área no condiciona ningún acceso, así que la tentación es
    // excluirla de la comparación. Pero SÍ se persiste (`users.subarea_id`), y
    // excluirla dejaría el botón deshabilitado justo cuando el único cambio del
    // usuario es ése — un cambio real imposible de guardar.
    expect(hasUnsavedChanges(ORIGINAL, { ...ORIGINAL, subareaId: "s-datos" })).toBe(true);
  });

  it("test_clearing_the_whole_subject_is_dirty: es la rama que revierte un error", () => {
    // El cuerpo vacío RETIRA el sujeto, y sin esta rama una asignación
    // equivocada no se revierte por API.
    expect(hasUnsavedChanges(ORIGINAL, EMPTY_MEMBER_SUBJECT_DRAFT)).toBe(true);
  });

  it("test_assigning_a_subject_to_a_user_that_had_none_is_dirty", () => {
    expect(
      hasUnsavedChanges(EMPTY_MEMBER_SUBJECT_DRAFT, { ...EMPTY_MEMBER_SUBJECT_DRAFT, areaId: "a-tech", levelId: "l-tech-1" })
    ).toBe(true);
  });

  it("test_an_untouched_empty_subject_is_not_dirty", () => {
    expect(
      hasUnsavedChanges(EMPTY_MEMBER_SUBJECT_DRAFT, { ...EMPTY_MEMBER_SUBJECT_DRAFT })
    ).toBe(false);
  });

  it("test_multiple_changed_fields_are_still_dirty", () => {
    expect(
      hasUnsavedChanges(ORIGINAL, { areaId: "a-mkt", levelId: "l-mkt-1", subareaId: "" })
    ).toBe(true);
  });

  it("test_argument_order_does_not_matter_for_a_pristine_comparison", () => {
    const current = { ...ORIGINAL };
    expect(hasUnsavedChanges(ORIGINAL, current)).toBe(hasUnsavedChanges(current, ORIGINAL));
  });
});
