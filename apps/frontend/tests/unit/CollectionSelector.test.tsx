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
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { CollectionSelector } from "@/components/molecules/CollectionSelector";

describe("CollectionSelector", () => {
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

    render(
      <CollectionSelector
        collectionIds={[]}
        activeCollectionId={null}
        onSelect={vi.fn()}
      />
    );
    const empty = screen.getByText(/colecciones/i);
    expect(empty).toBeInTheDocument();
    expect(empty.textContent ?? "").not.toMatch(/proyectos?/i);
  });
});
