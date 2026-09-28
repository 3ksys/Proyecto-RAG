/**
 * CollectionMultiSelector.test.tsx — Strict TDD (RED first).
 *
 * frontend-design-system §selector-multiple-de-colecciones-accesible. A hand-made
 * multi-select listbox (no dependency): button trigger + `listbox` with
 * `aria-multiselectable`, a tri-state "Todas" row, keyboard, Escape returning focus, and
 * click-outside closing.
 *
 * The component is PURE over its selection: it reports the next value and the test
 * re-renders with it, the same controlled shape the page uses.
 */

import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { CollectionMultiSelector } from "@/components/molecules/CollectionMultiSelector";
import type { SourcesCollectionSelection } from "@/lib/sourcesSelection";

const IDS = ["c1", "c2", "c3"];
const NAMES: Record<string, string> = { c1: "Tienda Nube", c2: "Otro Proyecto", c3: "Legales" };

function Controlled({
  initial,
  onChange = vi.fn(),
  ids = IDS,
}: {
  initial: SourcesCollectionSelection;
  onChange?: (next: SourcesCollectionSelection) => void;
  ids?: string[];
}) {
  const [selection, setSelection] = useState<SourcesCollectionSelection>(initial);
  return (
    <div>
      <CollectionMultiSelector
        collectionIds={ids}
        collectionNames={NAMES}
        selection={selection}
        onSelectionChange={(next) => {
          onChange(next);
          setSelection(next);
        }}
      />
      <button type="button">afuera</button>
    </div>
  );
}

function trigger() {
  return screen.getByRole("button", { name: /seleccionar colecciones/i });
}

function allRow() {
  return screen.getByRole("option", { name: "Todas las colecciones" });
}

describe("CollectionMultiSelector — trigger", () => {
  it("test_multi_selector_trigger_exposes_listbox_popup_and_expanded_state", async () => {
    const user = userEvent.setup();
    render(<Controlled initial="all" />);

    expect(trigger()).toHaveAttribute("aria-haspopup", "listbox");
    expect(trigger()).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();

    await user.click(trigger());

    expect(trigger()).toHaveAttribute("aria-expanded", "true");
    const listbox = screen.getByRole("listbox");
    expect(trigger()).toHaveAttribute("aria-controls", listbox.id);
    expect(listbox.id).not.toBe("");
  });

  it("test_multi_selector_trigger_label_reflects_all_one_or_many", () => {
    const { rerender } = render(
      <CollectionMultiSelector
        collectionIds={IDS}
        collectionNames={NAMES}
        selection="all"
        onSelectionChange={vi.fn()}
      />
    );
    expect(trigger()).toHaveTextContent("Todas las colecciones");

    rerender(
      <CollectionMultiSelector
        collectionIds={IDS}
        collectionNames={NAMES}
        selection={["c2"]}
        onSelectionChange={vi.fn()}
      />
    );
    expect(trigger()).toHaveTextContent("Otro Proyecto");
    expect(trigger()).toHaveAccessibleName(/Otro Proyecto/);

    rerender(
      <CollectionMultiSelector
        collectionIds={IDS}
        collectionNames={NAMES}
        selection={["c1", "c3"]}
        onSelectionChange={vi.fn()}
      />
    );
    expect(trigger()).toHaveTextContent("2 colecciones");

    rerender(
      <CollectionMultiSelector
        collectionIds={IDS}
        collectionNames={NAMES}
        selection={[]}
        onSelectionChange={vi.fn()}
      />
    );
    expect(trigger()).toHaveTextContent("Ninguna colección");
  });

  it("test_multi_selector_a_list_covering_every_collection_reads_as_a_list_not_all", async () => {
    // RELIABILITY-003: "Todas" means "every collection, including the next one". A list
    // that happens to cover today's set is NOT that, so it is shown as a list and the
    // "Todas" row reads `mixed` — until the user activates it, which stores "all".
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Controlled initial={["c1", "c2", "c3"]} onChange={onChange} />);

    expect(trigger()).toHaveTextContent("3 colecciones");
    expect(trigger()).not.toHaveTextContent("Todas las colecciones");

    await user.click(trigger());
    expect(allRow()).toHaveAttribute("aria-checked", "mixed");
    expect(allRow()).toHaveAttribute("aria-selected", "false");

    await user.click(allRow());
    expect(onChange).toHaveBeenLastCalledWith("all");
    expect(allRow()).toHaveAttribute("aria-checked", "true");
    expect(trigger()).toHaveTextContent("Todas las colecciones");
  });

  it("test_multi_selector_ticking_every_collection_keeps_a_list_not_all", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Controlled initial={["c1", "c2"]} onChange={onChange} />);
    await user.click(trigger());

    await user.click(screen.getByRole("option", { name: "Legales" }));

    expect(onChange).toHaveBeenLastCalledWith(["c1", "c2", "c3"]);
    expect(allRow()).toHaveAttribute("aria-checked", "mixed");
    expect(trigger()).toHaveTextContent("3 colecciones");
  });
});

describe("CollectionMultiSelector — empty resolved set", () => {
  it("test_multi_selector_with_no_collections_says_so_instead_of_an_empty_popup", () => {
    // Same copy as `CollectionSelector`'s empty state: an informative message,
    // not a trigger that opens onto nothing.
    render(
      <CollectionMultiSelector collectionIds={[]} selection="all" onSelectionChange={vi.fn()} />
    );
    expect(screen.getByText("No hay colecciones asignadas")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /seleccionar colecciones/i })
    ).not.toBeInTheDocument();
  });
});

describe("CollectionMultiSelector — listbox semantics", () => {
  it("test_multi_selector_listbox_is_multiselectable_with_aria_selected_options", async () => {
    const user = userEvent.setup();
    render(<Controlled initial={["c1"]} ids={["c1", "c2"]} />);
    await user.click(trigger());

    const listbox = screen.getByRole("listbox");
    expect(listbox).toHaveAttribute("aria-multiselectable", "true");
    expect(within(listbox).getByRole("option", { name: "Tienda Nube" })).toHaveAttribute(
      "aria-selected",
      "true"
    );
    expect(within(listbox).getByRole("option", { name: "Otro Proyecto" })).toHaveAttribute(
      "aria-selected",
      "false"
    );
  });

  it("test_multi_selector_all_row_is_tri_state", async () => {
    const user = userEvent.setup();
    const { unmount } = render(<Controlled initial="all" />);
    await user.click(trigger());
    expect(allRow()).toHaveAttribute("aria-checked", "true");
    unmount();

    const second = render(<Controlled initial={["c2"]} />);
    await user.click(trigger());
    expect(allRow()).toHaveAttribute("aria-checked", "mixed");
    second.unmount();

    render(<Controlled initial={[]} />);
    await user.click(trigger());
    expect(allRow()).toHaveAttribute("aria-checked", "false");
  });

  it("test_multi_selector_clicking_all_from_all_clears_and_from_mixed_selects_all", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Controlled initial={["c2"]} onChange={onChange} />);
    await user.click(trigger());

    await user.click(allRow());
    expect(onChange).toHaveBeenLastCalledWith("all");
    expect(allRow()).toHaveAttribute("aria-checked", "true");

    await user.click(allRow());
    expect(onChange).toHaveBeenLastCalledWith([]);
    expect(allRow()).toHaveAttribute("aria-checked", "false");

    // Ticking a single option reports the list, and the panel stays open.
    await user.click(screen.getByRole("option", { name: "Legales" }));
    expect(onChange).toHaveBeenLastCalledWith(["c3"]);
    expect(screen.getByRole("listbox")).toBeInTheDocument();
  });
});

describe("CollectionMultiSelector — keyboard", () => {
  it("test_multi_selector_arrows_home_end_move_focus_and_space_toggles", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Controlled initial="all" onChange={onChange} />);

    // ArrowDown on the closed trigger opens it, focus lands on the first option.
    trigger().focus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    expect(allRow()).toHaveFocus();

    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("option", { name: "Tienda Nube" })).toHaveFocus();

    await user.keyboard("{End}");
    expect(screen.getByRole("option", { name: "Legales" })).toHaveFocus();
    // Clamped at the end, not wrapped.
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("option", { name: "Legales" })).toHaveFocus();

    await user.keyboard("{ArrowUp}");
    expect(screen.getByRole("option", { name: "Otro Proyecto" })).toHaveFocus();

    await user.keyboard(" ");
    expect(onChange).toHaveBeenLastCalledWith(["c1", "c3"]);
    expect(screen.getByRole("option", { name: "Otro Proyecto" })).toHaveAttribute(
      "aria-selected",
      "false"
    );

    await user.keyboard("{Home}");
    expect(allRow()).toHaveFocus();
    await user.keyboard(" ");
    expect(onChange).toHaveBeenLastCalledWith("all");
  });

  it("test_multi_selector_escape_closes_and_returns_focus_to_the_trigger", async () => {
    const user = userEvent.setup();
    render(<Controlled initial="all" />);
    await user.click(trigger());
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("option", { name: "Tienda Nube" })).toHaveFocus();

    await user.keyboard("{Escape}");

    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(trigger()).toHaveAttribute("aria-expanded", "false");
    expect(trigger()).toHaveFocus();
  });
});

describe("CollectionMultiSelector — click outside", () => {
  it("test_multi_selector_click_outside_closes", async () => {
    const user = userEvent.setup();
    render(<Controlled initial="all" />);
    await user.click(trigger());
    expect(screen.getByRole("listbox")).toBeInTheDocument();

    // A mousedown INSIDE the panel does not close it...
    fireEvent.mouseDown(allRow());
    expect(screen.getByRole("listbox")).toBeInTheDocument();

    // ...one outside does.
    await user.click(screen.getByRole("button", { name: "afuera" }));
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(trigger()).toHaveAttribute("aria-expanded", "false");
  });
});
