/**
 * ShareConversationFlow.test.tsx — Strict TDD (RED first).
 *
 * Wires `useUsersDirectory` (recipients) + `useShareConversation` (the
 * mutation) + `toastStore` (the success confirmation, F.28) to
 * `ShareConversationModal` (F.26/F.27) — mirrors `ConversationDeleteFlow.tsx`'s
 * own "mounted ONLY while the flow's dialog is open" shape (identity-authz-
 * and-areas, design.md §7 S3b, task 5.9).
 *
 * Both hooks and `toastStore` are mocked at the module boundary — this
 * component's OWN scope is "does it wire the mutation's state to the modal's
 * props, map a 403 to R11 copy, and show the toast on success", not the
 * hooks' own HTTP contracts (covered by their own test files) or the modal's
 * own step logic (`ShareConversationModal.test.tsx`).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ShareConversationFlow } from "@/components/molecules/ShareConversationFlow";
import { useUsersDirectory } from "@/lib/api/useUsersDirectory";
import { useShareConversation } from "@/lib/api/useShareConversation";
import { toastStore } from "@/stores/toastStore";

vi.mock("@/lib/api/useUsersDirectory");
vi.mock("@/lib/api/useShareConversation");

const RECIPIENTS = [
  { id: "u-1", display_name: "Valentina Castro", email: "valentina.castro@tekiio.com" },
];

function mockDirectory(overrides: Record<string, unknown> = {}) {
  vi.mocked(useUsersDirectory).mockReturnValue({
    data: RECIPIENTS,
    isLoading: false,
    ...overrides,
  } as unknown as ReturnType<typeof useUsersDirectory>);
}

function mockShare(overrides: Record<string, unknown> = {}) {
  const mutateAsync = vi.fn().mockResolvedValue({ id: "conv-copy-1" });
  vi.mocked(useShareConversation).mockReturnValue({
    mutateAsync,
    isPending: false,
    ...overrides,
  } as unknown as ReturnType<typeof useShareConversation>);
  return mutateAsync;
}

beforeEach(() => {
  vi.clearAllMocks();
  toastStore.getState().dismiss();
  mockDirectory();
});

describe("ShareConversationFlow", () => {
  it("test_renders_the_share_modal_open_with_the_fetched_recipients", () => {
    mockShare();
    render(
      <ShareConversationFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="Preguntas sobre el roadmap"
        onClose={vi.fn()}
      />
    );

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /valentina castro/i })).toBeInTheDocument();
  });

  it("test_confirming_share_calls_the_mutation_with_conversation_and_recipient_ids", async () => {
    const user = userEvent.setup();
    const mutateAsync = mockShare();
    render(
      <ShareConversationFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="Preguntas sobre el roadmap"
        onClose={vi.fn()}
      />
    );

    await user.click(screen.getByText("Valentina Castro"));
    await user.click(screen.getByRole("button", { name: /siguiente/i }));
    await user.click(screen.getByTestId("share-conversation-modal-submit-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({
      conversationId: "c-1",
      recipientUserId: "u-1",
    });
  });

  it("test_success_shows_a_toast_naming_the_recipient_and_closes", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    mockShare();
    render(
      <ShareConversationFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="Preguntas sobre el roadmap"
        onClose={onClose}
      />
    );

    await user.click(screen.getByText("Valentina Castro"));
    await user.click(screen.getByRole("button", { name: /siguiente/i }));
    await user.click(screen.getByTestId("share-conversation-modal-submit-btn"));

    expect(onClose).toHaveBeenCalledOnce();
    expect(toastStore.getState().message).toMatch(/valentina castro/i);
  });

  it("test_a_403_error_maps_to_copy_naming_the_area_and_level_rule", async () => {
    const user = userEvent.setup();
    mockShare({
      mutateAsync: vi.fn().mockRejectedValue({ status: 403 }),
    });
    render(
      <ShareConversationFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="Preguntas sobre el roadmap"
        onClose={vi.fn()}
      />
    );

    await user.click(screen.getByText("Valentina Castro"));
    await user.click(screen.getByRole("button", { name: /siguiente/i }));
    await user.click(screen.getByTestId("share-conversation-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    // The RULE, not a cause: `rbac-authorization §forbidden-error-bien-definido`
    // makes every 403 body generic, so the client cannot tell "other area" from
    // "other level" from "no `compartir_conversaciones`". Copy that picked one
    // would be wrong two thirds of the time.
    expect(alert.textContent).toMatch(/misma área y nivel/i);
  });

  it("test_a_non_403_error_maps_to_a_generic_retry_message", async () => {
    const user = userEvent.setup();
    mockShare({
      mutateAsync: vi.fn().mockRejectedValue({ status: 500 }),
    });
    render(
      <ShareConversationFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="Preguntas sobre el roadmap"
        onClose={vi.fn()}
      />
    );

    await user.click(screen.getByText("Valentina Castro"));
    await user.click(screen.getByRole("button", { name: /siguiente/i }));
    await user.click(screen.getByTestId("share-conversation-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/no se pudo compartir/i);
  });

  it("test_closing_the_modal_calls_onClose", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    mockShare();
    render(
      <ShareConversationFlow
        projectId="p-1"
        conversationId="c-1"
        conversationTitle="Preguntas sobre el roadmap"
        onClose={onClose}
      />
    );

    await user.click(screen.getByRole("button", { name: /cancelar/i }));
    expect(onClose).toHaveBeenCalledOnce();
  });
});
