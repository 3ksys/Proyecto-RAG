/**
 * CollectionSelector.test.tsx — Strict TDD (RED first)
 *
 * Spec: selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat
 *   (RENAMED by adr-040-rename-restante from
 *   `selector-de-proyecto-se-pobla-del-conjunto-resuelto-y-no-gatea-el-chat`, itself
 *   RENAMED by Addendum 5 from `project-selector-populado-desde-claims`: the old slug
 *   named `claims.project_ids` as the source, and PR2b retired that claim from
 *   `MeResponse` and from `Claims`. The list comes from `GET /collections` — the set
 *   RESOLVED on the server — which is where this page already read the NAMES from.)
 * Tests:
 *   test_collection_selector_renders_the_resolved_collection_ids
 *   test_collection_selector_calls_on_select_with_new_id
 *   test_collection_selector_empty_informs_without_disabling_submit
 *   test_collection_selector_copy_says_collection_not_project
 *   test_collection_selector_without_a_selection_shows_the_placeholder
 *   test_collection_selector_selecting_the_first_collection_calls_on_select
 *   test_collection_selector_placeholder_never_calls_on_select
 */

import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { CollectionSelector } from "@/components/molecules/CollectionSelector";

/** The placeholder copy the spec fixes (chat-query §selector-de-coleccion-…). */
const PLACEHOLDER = "Elegí una colección";

/** The option labels of the rendered `<select>`, in order. */
function optionLabels(select: HTMLElement): string[] {
  return Array.from((select as HTMLSelectElement).options).map((o) => o.textContent ?? "");
}

describe("CollectionSelector", () => {
  // rebrand-tekiio-ui (chat-query §selector-de-coleccion-...): the selector adopts the
  // rebrand tokens and type scale, beside "Área de consulta", and its native-select
  // `bg-*` stays unconditional on its own tag (native-control-themed-background).
  it("test_collection_selector_adopts_the_rebrand_type_scale", () => {
    render(
      <CollectionSelector collectionIds={["p1", "p2"]} activeCollectionId="p1" onSelect={vi.fn()} />
    );
    const select = screen.getByRole("combobox");
    expect(select).toHaveClass("text-label-lg", "rounded-sm", "border-input", "bg-background", "h-10");
    expect(select).not.toHaveClass("text-sm");
  });

  it("test_collection_selector_renders_the_resolved_collection_ids", () => {
    render(
      <CollectionSelector
        collectionIds={["proj-1", "proj-2"]}
        activeCollectionId="proj-1"
        onSelect={vi.fn()}
      />
    );
    // Both options visible
    expect(screen.getByText("proj-1")).toBeInTheDocument();
    expect(screen.getByText("proj-2")).toBeInTheDocument();
    // Selected option
    const select = screen.getByRole("combobox");
    expect((select as HTMLSelectElement).value).toBe("proj-1");
    // With a selection that is in the list, the options are exactly the collections:
    // the placeholder is not offered.
    expect(optionLabels(select)).toEqual(["proj-1", "proj-2"]);
  });

  it("test_collection_selector_calls_on_select_with_new_id", async () => {
    const spy = vi.fn();
    const user = userEvent.setup();
    render(
      <CollectionSelector
        collectionIds={["p1", "p2"]}
        activeCollectionId="p1"
        onSelect={spy}
      />
    );
    const select = screen.getByRole("combobox");
    await user.selectOptions(select, "p2");
    expect(spy).toHaveBeenCalledWith("p2");
  });

  it("test_collection_selector_empty_informs_without_disabling_submit", () => {
    // A5 INVERTS the clause this test used to be named after. The requirement used to
    // demand that an empty list DISABLE the question's submit; that MUST is the
    // normative source of the closed chat screen, because an empty set is a LEGAL
    // configuration (a Member whose Level enables no folder) and a General-mode
    // question needs no collection at all.
    //
    // The old name also lied about its own body: it asserted only the message and
    // never a disabled control, so it would have passed either way. The sibling below
    // is what makes the new name checkable — a control OUTSIDE this molecule, which
    // the molecule must leave alone.
    render(
      <div>
        <CollectionSelector
          collectionIds={[]}
          activeCollectionId={null}
          onSelect={vi.fn()}
        />
        <button type="submit">Enviar</button>
      </div>
    );
    // Informs...
    expect(
      screen.getByText(/No hay colecciones asignadas/i)
    ).toBeInTheDocument();
    // ...and disables/hides nothing that is not its own.
    const submit = screen.getByRole("button", { name: "Enviar" });
    expect(submit).toBeInTheDocument();
    expect(submit).toBeEnabled();
  });

  it("test_collection_selector_copy_says_collection_not_project", () => {
    // BOTH HALVES IN ONE TEST, ON PURPOSE. A test that only asserts the absence
    // of "proyecto" passes with the control BROKEN: deleting the `aria-label`
    // outright would make it green. The second half — the control is still
    // reachable by an `aria-label` that names a collection — is what makes the
    // first half mean something.
    const { unmount } = render(
      <CollectionSelector
        collectionIds={["c1", "c2"]}
        activeCollectionId="c1"
        onSelect={vi.fn()}
      />
    );
    const select = screen.getByRole("combobox");
    const label = select.getAttribute("aria-label") ?? "";
    expect(label).not.toMatch(/proyectos?/i);
    expect(label).toMatch(/colecci[oó]n/i);
    // Reachable BY that label, not merely carrying it.
    expect(screen.getByLabelText(label)).toBe(select);
    unmount();

    const { unmount: unmountEmpty } = render(
      <CollectionSelector
        collectionIds={[]}
        activeCollectionId={null}
        onSelect={vi.fn()}
      />
    );
    const empty = screen.getByText(/colecciones/i);
    expect(empty).toBeInTheDocument();
    expect(empty.textContent ?? "").not.toMatch(/proyectos?/i);
    unmountEmpty();

    render(
      <CollectionSelector collectionIds={["c1", "c2"]} activeCollectionId={null} onSelect={vi.fn()} />
    );
    // The placeholder is visible copy too.
    const placeholder = screen.getByRole("option", { name: PLACEHOLDER });
    expect(placeholder.textContent ?? "").not.toMatch(/proyectos?/i);
    expect(placeholder.textContent ?? "").toMatch(/colecci[oó]n/i);
  });

  // Scenario: sin colección elegida, el selector muestra el placeholder y ninguna colección.
  // Both GIVENs in one test: a null id, and an id absent from the list — the second is
  // the one the drive-sync log reaches, because it filters the list it passes.
  it("test_collection_selector_without_a_selection_shows_the_placeholder", () => {
    for (const activeCollectionId of [null, "p9"]) {
      const { unmount } = render(
        <CollectionSelector
          collectionIds={["p1", "p2"]}
          activeCollectionId={activeCollectionId}
          onSelect={vi.fn()}
        />
      );
      const select = screen.getByRole("combobox") as HTMLSelectElement;
      const label = String(activeCollectionId);
      expect(select.value, label).toBe("");
      expect(select.selectedOptions[0]?.textContent, label).toBe(PLACEHOLDER);
      expect((screen.getByRole("option", { name: "p1" }) as HTMLOptionElement).selected, label).toBe(false);
      expect((screen.getByRole("option", { name: "p2" }) as HTMLOptionElement).selected, label).toBe(false);
      expect(optionLabels(select), label).toEqual([PLACEHOLDER, "p1", "p2"]);
      // `disabled`: the mouse cannot choose it.
      expect((screen.getByRole("option", { name: PLACEHOLDER }) as HTMLOptionElement).disabled, label).toBe(true);
      unmount();
    }
  });

  // Scenario: sin colección elegida, elegir la primera colección dispara onSelect.
  // THE MEASURED DEFECT. With no option matching `value`, the `<select>` displays its
  // first collection as if chosen, and a real browser fires NO `change` when the user
  // picks the option already displayed — so the first collection could not be chosen.
  // user-event dispatches `change` unconditionally, so it cannot reproduce the browser
  // by itself: the precondition below is what encodes it. "p1" MUST NOT already be the
  // displayed selection, or in a browser this pick is a no-op.
  it("test_collection_selector_selecting_the_first_collection_calls_on_select", async () => {
    const spy = vi.fn();
    const user = userEvent.setup();
    render(
      <CollectionSelector collectionIds={["p1", "p2"]} activeCollectionId={null} onSelect={spy} />
    );
    const select = screen.getByRole("combobox") as HTMLSelectElement;
    expect(select.value).not.toBe("p1");

    await user.selectOptions(select, "p1");

    expect(spy).toHaveBeenCalledTimes(1);
    expect(spy).toHaveBeenCalledWith("p1");
  });

  // Scenario: el placeholder no se puede elegir como colección.
  // Two paths, because `disabled` covers only one: the mouse (user-event skips a
  // disabled option), and the keyboard or an altered DOM, simulated by a raw `change`
  // to the empty value — which only the `onChange` guard stops.
  it("test_collection_selector_placeholder_never_calls_on_select", async () => {
    const spy = vi.fn();
    const user = userEvent.setup();
    render(
      <CollectionSelector collectionIds={["p1", "p2"]} activeCollectionId={null} onSelect={spy} />
    );
    const select = screen.getByRole("combobox") as HTMLSelectElement;

    await user.selectOptions(select, PLACEHOLDER);
    fireEvent.change(select, { target: { value: "" } });
    // The raw change really reached the empty value — otherwise the guard is untested.
    expect(select.value).toBe("");

    expect(spy).not.toHaveBeenCalled();
  });
});
