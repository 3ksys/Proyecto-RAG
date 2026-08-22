/**
 * ConversationInlineRenameField.test.tsx — Strict TDD (RED first).
 *
 * F.25's "Renombrar" menu item triggers THIS field rather than duplicating the
 * rename flow: it reuses useRenameConversation (the same hook
 * ConversationTitleClient.tsx already calls) and mirrors that component's own
 * commit/cancel contract EXACTLY (navbar-inline-rename-commits-on-enter-or-blur-
 * cancels-on-escape) — Enter/blur commits a non-empty trimmed title, Escape or an
 * empty/whitespace-only title cancels, neither issuing a request.
 *
 * `useRenameConversation` is mocked at the module boundary (mirrors
 * ConversationTitleClient.test.tsx's own convention) — this field's OWN scope is
 * "does it call the mutation with the right args and report the outcome to its
 * caller", not the mutation's HTTP contract (covered by useRenameConversation.test.ts).
 *
 * Spec: F.25 conversation chevron/kebab menu — rename capability wiring.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ConversationInlineRenameField } from "@/components/molecules/ConversationInlineRenameField";
import { useRenameConversation } from "@/lib/api/useRenameConversation";

vi.mock("@/lib/api/useRenameConversation");

function mockRename(mutate = vi.fn()) {
  vi.mocked(useRenameConversation).mockReturnValue({
    mutate,
  } as unknown as ReturnType<typeof useRenameConversation>);
  return mutate;
}

describe("ConversationInlineRenameField", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_renders_focused_textbox_seeded_with_the_initial_title", () => {
    mockRename();
    render(
      <ConversationInlineRenameField
        projectId="p-1"
        conversationId="c-1"
        initialTitle="Titulo original"
        onDone={vi.fn()}
      />
    );

    const input = screen.getByRole("textbox") as HTMLInputElement;
    expect(input.value).toBe("Titulo original");
    expect(input).toHaveFocus();
  });

  it("test_enter_commits_via_use_rename_conversation_and_reports_the_new_title", () => {
    const mutate = mockRename();
    const onDone = vi.fn();
    render(
      <ConversationInlineRenameField
        projectId="p-1"
        conversationId="c-1"
        initialTitle="Titulo original"
        onDone={onDone}
      />
    );

    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Titulo nuevo" } });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(mutate).toHaveBeenCalledWith({ conversationId: "c-1", title: "Titulo nuevo" });
    expect(onDone).toHaveBeenCalledWith("Titulo nuevo");
  });

  it("test_blur_commits_the_edited_title", () => {
    const mutate = mockRename();
    const onDone = vi.fn();
    render(
      <ConversationInlineRenameField
        projectId="p-1"
        conversationId="c-1"
        initialTitle="Titulo original"
        onDone={onDone}
      />
    );

    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Editado via blur" } });
    fireEvent.blur(input);

    expect(mutate).toHaveBeenCalledWith({ conversationId: "c-1", title: "Editado via blur" });
    expect(onDone).toHaveBeenCalledWith("Editado via blur");
  });

  it("test_escape_cancels_without_a_request", () => {
    const mutate = mockRename();
    const onDone = vi.fn();
    render(
      <ConversationInlineRenameField
        projectId="p-1"
        conversationId="c-1"
        initialTitle="Titulo original"
        onDone={onDone}
      />
    );

    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Cambio descartado" } });
    fireEvent.keyDown(input, { key: "Escape" });

    expect(mutate).not.toHaveBeenCalled();
    expect(onDone).toHaveBeenCalledWith();
  });

  it("test_empty_title_cancels_instead_of_erroring", () => {
    const mutate = mockRename();
    const onDone = vi.fn();
    render(
      <ConversationInlineRenameField
        projectId="p-1"
        conversationId="c-1"
        initialTitle="Titulo original"
        onDone={onDone}
      />
    );

    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "   " } });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(mutate).not.toHaveBeenCalled();
    expect(onDone).toHaveBeenCalledWith();
  });

  it("test_an_unrelated_key_neither_commits_nor_cancels", () => {
    const mutate = mockRename();
    const onDone = vi.fn();
    render(
      <ConversationInlineRenameField
        projectId="p-1"
        conversationId="c-1"
        initialTitle="Titulo original"
        onDone={onDone}
      />
    );

    fireEvent.keyDown(screen.getByRole("textbox"), { key: "a" });

    expect(mutate).not.toHaveBeenCalled();
    expect(onDone).not.toHaveBeenCalled();
  });
});
