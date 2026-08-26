/**
 * RecipientPickerList.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger F.31 ("Recipient picker for the share modal",
 * frame 1873:18820, openspec/metrics/figma-migration-ledger.json batch F).
 * Verified against the ledger's own note: four rows, each a PERSON — name at
 * 14/20 medium plus email at 12/16 regular. Fed by `GET /users/directory`
 * (`useUsersDirectory`, R10) — this molecule itself is pure, no hooks, no
 * HTTP: the caller (`ShareConversationModal.tsx`) supplies `recipients`.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RecipientPickerList } from "@/components/molecules/RecipientPickerList";
import type { UserDirectoryEntry } from "@/types/api";

const RECIPIENTS: UserDirectoryEntry[] = [
  { id: "u-1", display_name: "Valentina Castro", email: "valentina.castro@tekiio.com" },
  { id: "u-2", display_name: "Martín Fernández", email: "martin.fernandez@tekiio.com" },
  { id: "u-3", display_name: "Lucía Gómez", email: "lucia.gomez@tekiio.com" },
  { id: "u-4", display_name: "Nicolás Herrera", email: "nicolas.herrera@tekiio.com" },
];

describe("RecipientPickerList — rendering", () => {
  it("test_recipient_picker_renders_one_option_per_recipient_with_name_and_email", () => {
    render(
      <RecipientPickerList recipients={RECIPIENTS} selectedId={null} onSelect={vi.fn()} />
    );

    for (const recipient of RECIPIENTS) {
      expect(screen.getByText(recipient.display_name)).toBeInTheDocument();
      expect(screen.getByText(recipient.email)).toBeInTheDocument();
    }
    expect(screen.getAllByRole("option")).toHaveLength(4);
  });

  it("test_recipient_picker_renders_an_empty_message_when_recipients_is_empty", () => {
    render(<RecipientPickerList recipients={[]} selectedId={null} onSelect={vi.fn()} />);
    expect(screen.getByText(/no hay destinatarios disponibles/i)).toBeInTheDocument();
    expect(screen.queryAllByRole("option")).toHaveLength(0);
  });

  it("test_recipient_picker_renders_a_loading_indicator_when_isLoading", () => {
    render(
      <RecipientPickerList recipients={[]} selectedId={null} onSelect={vi.fn()} isLoading />
    );
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.queryAllByRole("option")).toHaveLength(0);
  });
});

describe("RecipientPickerList — selection", () => {
  it("test_recipient_picker_marks_the_selected_option_aria_selected", () => {
    render(
      <RecipientPickerList recipients={RECIPIENTS} selectedId="u-2" onSelect={vi.fn()} />
    );

    const options = screen.getAllByRole("option");
    expect(options[0]).toHaveAttribute("aria-selected", "false");
    expect(options[1]).toHaveAttribute("aria-selected", "true");
  });

  it("test_recipient_picker_clicking_an_option_calls_onSelect_with_its_id", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <RecipientPickerList recipients={RECIPIENTS} selectedId={null} onSelect={onSelect} />
    );

    await user.click(screen.getByText("Lucía Gómez"));

    expect(onSelect).toHaveBeenCalledWith("u-3");
  });
});
