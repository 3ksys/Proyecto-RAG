/**
 * ConversationDeleteFlow.test.tsx — Strict TDD (RED first).
 *
 * Wires useDeleteConversation + useRouter to DeleteConversationDialog (F.25).
 * Mounted ONLY while the row's delete dialog is open (mirrors
 * ConversationInlineRenameField.tsx's own "conditionally mounted, on purpose"
 * note) — every mutation/router hook this component calls stays out of the
 * row's default render path.
 *
 * `useDeleteConversation` and `next/navigation`'s `useRouter` are both mocked at
 * the module boundary — this component's OWN scope is "does it wire the
 * mutation's state to the dialog's props correctly, and does it navigate away
 * only when the deleted conversation was the active one", not the mutation's
 * HTTP contract (useDeleteConversation.test.ts) or the dialog's own copy
 * (DeleteConversationDialog.test.tsx).
 *
 * Spec: F.25 conversation chevron/kebab menu — delete capability wiring.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ConversationDeleteFlow } from "@/components/molecules/ConversationDeleteFlow";
import { useDeleteConversation } from "@/lib/api/useDeleteConversation";

const { mockPush } = vi.hoisted(() => ({ mockPush: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
}));

vi.mock("@/lib/api/useDeleteConversation");

// Loosely typed on purpose: fixtures below pass simplified error shapes
// ({ status } / { timeout }) and narrowly-typed `mutate` stubs — this helper's
// own `as unknown as ReturnType<...>` cast at the end is what makes the mock
// satisfy the real hook's type, so the intermediate shape does not need to.
function mockDelete(overrides: Record<string, unknown> = {}) {
  const mutate = vi.fn();
  vi.mocked(useDeleteConversation).mockReturnValue({
    mutate,
    isPending: false,
    isError: false,
    error: null,
    ...overrides,
  } as unknown as ReturnType<typeof useDeleteConversation>);
  return mutate;
}

describe("ConversationDeleteFlow", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_renders_the_dialog_open_and_named_for_the_conversation", () => {
    mockDelete();
    render(
      <ConversationDeleteFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="Como configuro una nota de credito"
        isActiveConversation={false}
        onClose={vi.fn()}
      />
    );

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(
      screen.getByText(
        (_, node) => node?.textContent === '¿Eliminar "Como configuro una nota de credito"?'
      )
    ).toBeInTheDocument();
  });

  it("test_confirm_calls_mutate_with_the_conversation_id", async () => {
    const user = userEvent.setup();
    const mutate = mockDelete();
    render(
      <ConversationDeleteFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="conversacion"
        isActiveConversation={false}
        onClose={vi.fn()}
      />
    );

    await user.click(screen.getByRole("button", { name: /^eliminar$/i }));

    expect(mutate).toHaveBeenCalledWith(
      { conversationId: "c-1" },
      expect.objectContaining({ onSuccess: expect.any(Function) })
    );
  });

  it("test_cancel_calls_onClose_without_deleting", async () => {
    const user = userEvent.setup();
    const mutate = mockDelete();
    const onClose = vi.fn();
    render(
      <ConversationDeleteFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="conversacion"
        isActiveConversation={false}
        onClose={onClose}
      />
    );

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(mutate).not.toHaveBeenCalled();
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("test_pending_state_disables_the_confirm_button", () => {
    mockDelete({ isPending: true });
    render(
      <ConversationDeleteFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="conversacion"
        isActiveConversation={false}
        onClose={vi.fn()}
      />
    );

    expect(screen.getByRole("button", { name: /eliminando|eliminar/i })).toBeDisabled();
  });

  it("test_409_error_surfaces_retryable_copy", () => {
    mockDelete({ isError: true, error: { status: 409 } });
    render(
      <ConversationDeleteFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="conversacion"
        isActiveConversation={false}
        onClose={vi.fn()}
      />
    );

    expect(screen.getByText(/modificando|proceso|espera|esperá|de nuevo/i)).toBeInTheDocument();
  });

  it("test_timeout_error_surfaces_non_committal_copy", () => {
    mockDelete({ isError: true, error: { timeout: true } });
    render(
      <ConversationDeleteFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="conversacion"
        isActiveConversation={false}
        onClose={vi.fn()}
      />
    );

    const message = screen.getByTestId("delete-conversation-error-message").textContent;
    expect(message).toBeTruthy();
    expect(message).not.toMatch(/no se elimin[oó]/i);
  });

  it("test_on_success_closes_and_navigates_away_when_the_deleted_conversation_was_active", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const mutate = vi.fn((_vars, opts: { onSuccess?: () => void }) => {
      opts.onSuccess?.();
    });
    mockDelete({ mutate });
    render(
      <ConversationDeleteFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="conversacion"
        isActiveConversation
        onClose={onClose}
      />
    );

    await user.click(screen.getByRole("button", { name: /^eliminar$/i }));

    expect(onClose).toHaveBeenCalledOnce();
    expect(mockPush).toHaveBeenCalledWith("/chat");
  });

  it("test_on_success_closes_without_navigating_when_the_deleted_conversation_was_not_active", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const mutate = vi.fn((_vars, opts: { onSuccess?: () => void }) => {
      opts.onSuccess?.();
    });
    mockDelete({ mutate });
    render(
      <ConversationDeleteFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="conversacion"
        isActiveConversation={false}
        onClose={onClose}
      />
    );

    await user.click(screen.getByRole("button", { name: /^eliminar$/i }));

    expect(onClose).toHaveBeenCalledOnce();
    expect(mockPush).not.toHaveBeenCalled();
  });
});
