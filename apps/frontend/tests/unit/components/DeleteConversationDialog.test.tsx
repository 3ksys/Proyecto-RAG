/**
 * DeleteConversationDialog.test.tsx — Strict TDD (RED first).
 *
 * Pure molecule over components/ui/dialog.tsx (Radix), mirroring
 * DeleteConfirmDialog.tsx's controlled-dialog contract for a DIFFERENT resource
 * (conversations, not sources) — see that component's own header for why this is
 * a new sibling file rather than a generalization.
 *
 * MUST name the conversation being deleted. MUST render distinct copy for a 409
 * (retryable — a lock timeout or a turn committed mid-delete,
 * `api/routers/conversations.py`'s delete_conversation) vs. a generic failure vs.
 * a timeout (non-committal — the delete may have already committed). Stays OPEN
 * on error; closing on success is the caller's responsibility.
 *
 * Spec: F.25 conversation chevron/kebab menu — delete capability wiring.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DeleteConversationDialog } from "@/components/molecules/DeleteConversationDialog";

describe("DeleteConversationDialog", () => {
  it("test_does_not_render_dialog_content_when_closed", () => {
    render(
      <DeleteConversationDialog
        open={false}
        conversationTitle="Como configuro una nota de credito"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_names_the_conversation_being_deleted", () => {
    render(
      <DeleteConversationDialog
        open
        conversationTitle="Como configuro una nota de credito"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(
      screen.getByText(
        (_, node) => node?.textContent === '¿Eliminar "Como configuro una nota de credito"?'
      )
    ).toBeInTheDocument();
  });

  it("test_confirm_button_calls_onConfirm", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={onConfirm}
        onOpenChange={vi.fn()}
      />
    );
    await user.click(screen.getByRole("button", { name: /^eliminar$/i }));
    expect(onConfirm).toHaveBeenCalledOnce();
  });

  it("test_cancel_button_calls_onOpenChange_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={onOpenChange}
      />
    );
    await user.click(screen.getByRole("button", { name: /cancelar/i }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("test_no_error_renders_no_error_message", () => {
    render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.queryByTestId("delete-conversation-error-message")).not.toBeInTheDocument();
  });

  it("test_409_error_renders_retryable_copy_and_stays_open", () => {
    render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={409}
      />
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText(/modificando|proceso|espera|esperá|de nuevo/i)).toBeInTheDocument();
  });

  it("test_generic_error_renders_distinct_copy_from_409", () => {
    render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={500}
      />
    );
    const genericMessage = screen.getByTestId("delete-conversation-error-message").textContent;
    cleanup();

    const { getByTestId } = render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={409}
      />
    );
    const retryableMessage = getByTestId("delete-conversation-error-message").textContent;

    expect(genericMessage).toBeTruthy();
    expect(retryableMessage).toBeTruthy();
    expect(genericMessage).not.toBe(retryableMessage);
  });

  // A timeout's outcome is UNKNOWN — the copy must never claim the delete did not
  // happen, and must be textContent-distinct from both the 409 and generic copy.
  it("test_timeout_error_renders_non_committal_copy_distinct_from_409_and_generic", () => {
    render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        isTimeout
      />
    );
    const timeoutMessage = screen.getByTestId("delete-conversation-error-message").textContent;
    expect(timeoutMessage).toBeTruthy();
    expect(timeoutMessage).not.toMatch(/no se elimin[oó]/i);
    cleanup();

    const { getByTestId } = render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={409}
      />
    );
    const conflictMessage = getByTestId("delete-conversation-error-message").textContent;
    cleanup();

    const { getByTestId: getByTestId2 } = render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={500}
      />
    );
    const genericMessage = getByTestId2("delete-conversation-error-message").textContent;

    expect(timeoutMessage).not.toBe(conflictMessage);
    expect(timeoutMessage).not.toBe(genericMessage);
  });

  it("test_confirm_button_disabled_while_pending", () => {
    render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        isPending
      />
    );
    expect(screen.getByRole("button", { name: /eliminando|eliminar/i })).toBeDisabled();
  });

  // RESIL-106 precedent (DeleteConfirmDialog): both footer buttons disable while
  // isPending, but Radix Dialog still fires onOpenChange on Escape/overlay-click/the
  // header's X unless every dismissal path is routed through the same pending guard.
  // This is the delete-confirmation guard: the ONE thing that prevents an in-flight,
  // irreversible delete's outcome from being silently discarded.
  it("test_dialog_blocks_dismissal_via_escape_while_pending", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={onOpenChange}
        isPending
      />
    );

    await user.keyboard("{Escape}");

    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("test_dialog_allows_dismissal_via_escape_when_not_pending", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <DeleteConversationDialog
        open
        conversationTitle="conversacion"
        onConfirm={vi.fn()}
        onOpenChange={onOpenChange}
      />
    );

    await user.keyboard("{Escape}");

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
