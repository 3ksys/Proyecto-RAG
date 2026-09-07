/**
 * MemberSubjectFields.test.tsx — Strict TDD (RED first).
 *
 * PR3b. Los tres campos del sujeto de Miembro —Área, Nivel, Sub-área—
 * ENCADENADOS: el Nivel elegible y la Sub-área elegible dependen del Área.
 * Reemplaza a `RoleSelectField`, que ofrecía los 5 valores de un enum retirado.
 *
 * LO QUE ESTE COMPONENTE TIENE QUE VOLVER INEXPRESABLE
 * -----------------------------------------------------
 * No alcanza con que el backend rechace la disyunción inválida: el formulario no
 * tiene que poder ARMARLA. Dos casos concretos, los dos con test acá:
 *
 * 1. **Un Nivel de otra Área.** La incoherencia cross-área satisface las dos
 *    FKs compuestas y sólo la rechaza el handler, así que las opciones de Nivel
 *    salen SIEMPRE del Área elegida y cambiar de Área limpia lo elegido.
 * 2. **Un id que no existe.** Las opciones son las del catálogo real
 *    (`GET /areas`), nunca los tres Niveles sintetizados desde su número —el
 *    modelo los declara fijos, así que fabricarlos parece seguro y produce un
 *    `level_id` inexistente—.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemberSubjectFields } from "@/components/molecules/MemberSubjectFields";
import { EMPTY_MEMBER_SUBJECT_DRAFT } from "@/lib/users/memberSubjectDraft";
import type { MemberSubjectDraft } from "@/lib/users/memberSubjectDraft";
import type { Area } from "@/types/api";

const AREAS: Area[] = [
  {
    id: "a-mkt",
    name: "Marketing",
    levels: [{ id: "l-mkt-1", level_number: 1, alias: null }],
    subareas: [],
    folders_linked_count: 0,
  },
  {
    id: "a-tech",
    name: "Tecnología",
    levels: [
      { id: "l-tech-1", level_number: 1, alias: null },
      { id: "l-tech-3", level_number: 3, alias: "Jefatura" },
    ],
    subareas: [
      { id: "s-datos", name: "Datos" },
      { id: "s-plataforma", name: "Plataforma" },
    ],
    folders_linked_count: 0,
  },
];

function renderFields(overrides: Partial<Parameters<typeof MemberSubjectFields>[0]> = {}) {
  const props = {
    value: EMPTY_MEMBER_SUBJECT_DRAFT,
    areas: AREAS,
    onChange: vi.fn(),
    ...overrides,
  };
  return { ...render(<MemberSubjectFields {...props} />), props };
}

function draft(overrides: Partial<MemberSubjectDraft> = {}): MemberSubjectDraft {
  return { ...EMPTY_MEMBER_SUBJECT_DRAFT, ...overrides };
}

describe("MemberSubjectFields — Área", () => {
  it("test_member_fields_offer_every_area_of_the_catalog_plus_the_unassigned_option", () => {
    renderFields();
    const options = Array.from(
      screen.getByLabelText("Área").querySelectorAll("option")
    ).map((o) => o.textContent);
    // "Sin asignar" es una opción REAL, no un placeholder deshabilitado: el
    // sujeto es opcional y no elegir Área es una decisión válida.
    expect(options).toEqual(["Sin asignar", "Marketing", "Tecnología"]);
  });

  it("test_member_fields_selecting_an_area_reports_the_area_and_clears_its_children", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    renderFields({
      value: draft({ areaId: "a-tech", levelId: "l-tech-3", subareaId: "s-datos" }),
      onChange,
    });

    await user.selectOptions(screen.getByLabelText("Área"), "a-mkt");

    // Los hijos se limpian: un Nivel de Tecnología con el Área Marketing pasa
    // las dos FKs compuestas y sólo lo rechaza el handler con 422.
    expect(onChange).toHaveBeenCalledWith({ areaId: "a-mkt", levelId: "", subareaId: "" });
  });
});

describe("MemberSubjectFields — Nivel, encadenado al Área", () => {
  it("test_member_fields_level_is_disabled_until_an_area_is_chosen", () => {
    renderFields();
    expect(screen.getByLabelText("Nivel")).toBeDisabled();
  });

  it("test_member_fields_level_offers_only_the_levels_of_the_chosen_area", () => {
    renderFields({ value: draft({ areaId: "a-tech" }) });
    const options = Array.from(
      screen.getByLabelText("Nivel").querySelectorAll("option")
    ).map((o) => o.textContent);
    expect(options).toEqual(["Seleccionar Nivel", "Nivel 1", "Jefatura"]);
  });

  it("test_member_fields_level_options_never_include_another_areas_level", () => {
    renderFields({ value: draft({ areaId: "a-mkt" }) });
    const values = Array.from(
      screen.getByLabelText("Nivel").querySelectorAll("option")
    ).map((o) => (o as HTMLOptionElement).value);
    expect(values).toEqual(["", "l-mkt-1"]);
    expect(values).not.toContain("l-tech-1");
  });

  it("test_member_fields_level_options_are_the_ones_that_exist_not_three_synthesized", () => {
    // `Marketing` tiene UN Nivel en el catálogo. El modelo declara 3 por Área,
    // así que sintetizar los otros dos parece seguro: produciría un `level_id`
    // inventado y un 422 `unknown area or level`.
    renderFields({ value: draft({ areaId: "a-mkt" }) });
    const options = screen.getByLabelText("Nivel").querySelectorAll("option");
    expect(options).toHaveLength(2);
  });

  it("test_member_fields_selecting_a_level_reports_it_without_touching_the_area", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    renderFields({ value: draft({ areaId: "a-tech" }), onChange });

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-3");

    expect(onChange).toHaveBeenCalledWith({
      areaId: "a-tech",
      levelId: "l-tech-3",
      subareaId: "",
    });
  });
});

describe("MemberSubjectFields — Sub-área, opcional e informativa", () => {
  it("test_member_fields_subarea_is_disabled_until_an_area_is_chosen", () => {
    renderFields();
    expect(screen.getByLabelText("Sub-área")).toBeDisabled();
  });

  it("test_member_fields_subarea_offers_only_the_subareas_of_the_chosen_area", () => {
    renderFields({ value: draft({ areaId: "a-tech" }) });
    const options = Array.from(
      screen.getByLabelText("Sub-área").querySelectorAll("option")
    ).map((o) => o.textContent);
    expect(options).toEqual(["Sin Sub-área", "Datos", "Plataforma"]);
  });

  it("test_member_fields_says_so_when_the_area_has_no_subareas_instead_of_an_empty_select", () => {
    // Es el caso NORMAL de todo despliegue hoy: `subareas` no tiene ningún
    // escritor. Un `<select>` con una sola opción vacía se lee como un control
    // roto; decirlo es la verdad.
    renderFields({ value: draft({ areaId: "a-mkt" }) });

    expect(screen.getByLabelText("Sub-área")).toBeDisabled();
    expect(screen.getByText(/no tiene sub-áreas/i)).toBeInTheDocument();
  });

  it("test_member_fields_selecting_a_subarea_reports_it", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    renderFields({ value: draft({ areaId: "a-tech", levelId: "l-tech-1" }), onChange });

    await user.selectOptions(screen.getByLabelText("Sub-área"), "s-plataforma");

    expect(onChange).toHaveBeenCalledWith({
      areaId: "a-tech",
      levelId: "l-tech-1",
      subareaId: "s-plataforma",
    });
  });
});

describe("MemberSubjectFields — el par incompleto se dice, no se manda", () => {
  it("test_member_fields_warn_about_an_area_without_its_level", () => {
    renderFields({ value: draft({ areaId: "a-tech" }) });
    expect(screen.getByRole("alert")).toHaveTextContent(/nivel/i);
  });

  it("test_member_fields_do_not_warn_for_a_complete_pair", () => {
    renderFields({ value: draft({ areaId: "a-tech", levelId: "l-tech-1" }) });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("test_member_fields_do_not_warn_for_an_empty_draft: el sujeto es OPCIONAL", () => {
    renderFields();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("MemberSubjectFields — disabled", () => {
  it("test_member_fields_disable_every_control_while_submitting", () => {
    renderFields({ value: draft({ areaId: "a-tech" }), disabled: true });
    expect(screen.getByLabelText("Área")).toBeDisabled();
    expect(screen.getByLabelText("Nivel")).toBeDisabled();
    expect(screen.getByLabelText("Sub-área")).toBeDisabled();
  });
});
