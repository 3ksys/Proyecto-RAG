/**
 * ShareConversationModal.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger F.26/F.27 ("compartir chat - modal", states 1/2,
 * frames 1873:18821/1873:18841). Two states of ONE modal, diffed (same idiom
 * `EditUserModal.tsx` already established for its own pristine/dirty pair):
 *
 *   - "select" (F.26): `RecipientPickerList` (F.31) + Cancelar/Siguiente.
 *   - "confirm" (F.27): "¿Compartir con X?" + Atrás/Compartir.
 *
 * D10 (design.md — copy/snapshot, not shared access): the confirm step's
 * copy must not imply live/synced access — verified by an explicit test
 * below, not merely by review, since this was a deliberate product decision
 * and NOT a limitation to paper over.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ShareConversationModal } from "@/components/organisms/ShareConversationModal";
import type { UserDirectoryEntry } from "@/types/api";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

const RECIPIENTS: UserDirectoryEntry[] = [
  { id: "u-1", display_name: "Valentina Castro", email: "valentina.castro@tekiio.com" },
  { id: "u-2", display_name: "Martín Fernández", email: "martin.fernandez@tekiio.com" },
];

function renderModal(overrides: Partial<Parameters<typeof ShareConversationModal>[0]> = {}) {
  const props = {
    open: true,
    onOpenChange: vi.fn(),
    conversationTitle: "Preguntas sobre el roadmap",
    recipients: RECIPIENTS,
    onShare: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };
  return { ...render(<ShareConversationModal {...props} />), props };
}

describe("ShareConversationModal — visibility", () => {
  it("test_share_modal_renders_nothing_when_closed", () => {
    renderModal({ open: false });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_share_modal_renders_the_title_when_open", () => {
    renderModal();
    expect(
      within(screen.getByRole("dialog")).getByText("Compartir conversación")
    ).toBeInTheDocument();
  });
});

describe("ShareConversationModal — select step (F.26)", () => {
  it("test_share_modal_opens_on_the_select_step_with_the_recipient_picker", () => {
    renderModal();
    expect(screen.getAllByRole("option")).toHaveLength(2);
  });

  it("test_share_modal_siguiente_is_disabled_until_a_recipient_is_selected", () => {
    renderModal();
    expect(screen.getByRole("button", { name: /siguiente/i })).toBeDisabled();
  });

  it("test_share_modal_selecting_a_recipient_enables_siguiente", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.click(screen.getByText("Valentina Castro"));

    expect(screen.getByRole("button", { name: /siguiente/i })).not.toBeDisabled();
  });

  it("test_share_modal_cancelar_on_the_select_step_calls_on_open_change_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    renderModal({ onOpenChange });

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});

describe("ShareConversationModal — confirm step (F.27)", () => {
  async function advanceToConfirm(overrides = {}) {
    const user = userEvent.setup();
    const utils = renderModal(overrides);
    await user.click(screen.getByText("Valentina Castro"));
    await user.click(screen.getByRole("button", { name: /siguiente/i }));
    return { user, ...utils };
  }

  it("test_share_modal_confirm_step_names_the_recipient_and_the_conversation", async () => {
    await advanceToConfirm();

    const dialog = screen.getByRole("dialog");
    expect(dialog.textContent).toMatch(/valentina castro/i);
    expect(dialog.textContent).toMatch(/preguntas sobre el roadmap/i);
  });

  it("test_share_modal_confirm_step_copy_never_implies_live_or_synced_access: D10 is a copy/snapshot, not shared access", async () => {
    await advanceToConfirm();

    const dialog = screen.getByRole("dialog");
    const text = dialog.textContent?.toLowerCase() ?? "";
    expect(text).not.toMatch(/en tiempo real|sincroniz|acceso compartido|en vivo/);
  });

  it("test_share_modal_confirm_step_states_the_recipient_gets_their_own_copy", async () => {
    // RELI-003. The blacklist assertion above is necessary and NOT sufficient:
    // it passes on an empty string, so DELETING the disclosure paragraph
    // entirely leaves it green. D10's whole user-facing contract -- "this is a
    // snapshot, not shared access" -- would ship silently missing.
    //
    // These two assertions are the positive half. They pin what the copy must
    // SAY, not merely what it must avoid: the recipient receives their own
    // copy, and messages added later are not shared into it.
    await advanceToConfirm();

    const text = screen.getByRole("dialog").textContent?.toLowerCase() ?? "";

    expect(text).toMatch(/su propia copia/);
    expect(text).toMatch(/no se agregan a esa copia/);
  });

  it("test_share_modal_atras_returns_to_the_select_step_keeping_the_selection", async () => {
    const { user } = await advanceToConfirm();

    await user.click(screen.getByRole("button", { name: /atrás/i }));

    expect(screen.getAllByRole("option")).toHaveLength(2);
    expect(screen.getByRole("option", { name: /valentina castro/i })).toHaveAttribute(
      "aria-selected",
      "true"
    );
  });

  it("test_share_modal_compartir_calls_on_share_with_the_selected_recipient_id", async () => {
    const onShare = vi.fn().mockResolvedValue(undefined);
    const { user } = await advanceToConfirm({ onShare });

    await user.click(screen.getByRole("button", { name: /^compartir$/i }));

    await waitFor(() => expect(onShare).toHaveBeenCalledWith("u-1"));
  });

  it("test_share_modal_submitting_disables_compartir_and_atras", async () => {
    const { promise, resolve } = deferred<void>();
    const onShare = vi.fn().mockReturnValue(promise);
    const { user } = await advanceToConfirm({ onShare });

    const submitBtn = screen.getByTestId("share-conversation-modal-submit-btn");
    await user.click(submitBtn);

    expect(submitBtn).toBeDisabled();
    expect(submitBtn).toHaveAttribute("aria-busy", "true");
    expect(submitBtn).toHaveTextContent("Compartiendo...");
    expect(screen.getByRole("button", { name: /atrás/i })).toBeDisabled();

    resolve();
    await waitFor(() => expect(submitBtn).not.toBeDisabled());
  });

  it("test_share_modal_success_closes_the_modal", async () => {
    const onOpenChange = vi.fn();
    const onShare = vi.fn().mockResolvedValue(undefined);
    const { user } = await advanceToConfirm({ onOpenChange, onShare });

    await user.click(screen.getByRole("button", { name: /^compartir$/i }));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });

  it("test_share_modal_403_r11_error_renders_tailored_copy_and_stays_open", async () => {
    const onOpenChange = vi.fn();
    const onShare = vi
      .fn()
      .mockRejectedValue(
        new Error("Solo se puede compartir con personas de tu misma área y nivel.")
      );
    const { user } = await advanceToConfirm({ onOpenChange, onShare });

    await user.click(screen.getByRole("button", { name: /^compartir$/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "Solo se puede compartir con personas de tu misma área y nivel."
    );
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
  });

  it("test_share_modal_rejection_without_an_error_instance_falls_back_to_a_generic_message", async () => {
    const onShare = vi.fn().mockRejectedValue("network down");
    const { user } = await advanceToConfirm({ onShare });

    await user.click(screen.getByRole("button", { name: /^compartir$/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/no se pudo compartir/i);
  });
});

describe("ShareConversationModal — reopening resets to the select step", () => {
  it("test_share_modal_reopen_resets_selection_and_step", async () => {
    const user = userEvent.setup();
    const { rerender } = render(
      <ShareConversationModal
        open
        onOpenChange={vi.fn()}
        conversationTitle="Preguntas sobre el roadmap"
        recipients={RECIPIENTS}
        onShare={vi.fn().mockResolvedValue(undefined)}
      />
    );

    await user.click(screen.getByText("Valentina Castro"));
    await user.click(screen.getByRole("button", { name: /siguiente/i }));
    expect(screen.getByRole("button", { name: /^compartir$/i })).toBeInTheDocument();

    rerender(
      <ShareConversationModal
        open={false}
        onOpenChange={vi.fn()}
        conversationTitle="Preguntas sobre el roadmap"
        recipients={RECIPIENTS}
        onShare={vi.fn().mockResolvedValue(undefined)}
      />
    );
    rerender(
      <ShareConversationModal
        open
        onOpenChange={vi.fn()}
        conversationTitle="Preguntas sobre el roadmap"
        recipients={RECIPIENTS}
        onShare={vi.fn().mockResolvedValue(undefined)}
      />
    );

    expect(screen.getAllByRole("option")).toHaveLength(2);
    expect(screen.getByRole("button", { name: /siguiente/i })).toBeDisabled();
  });
});
