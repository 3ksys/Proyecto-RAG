/**
 * ChatPanel.feedback.test.tsx — the persisted vote, end to end inside the panel: the
 * REAL `useAnswerFeedback` over a real QueryClient, with only `apiClient` faked.
 *
 * Spec: chat-query §use-answer-feedback-persiste-el-voto-desde-lib-api;
 * support-agent-answer-experience §feedback-confirmation-is-an-announced-live-region-
 * not-a-tooltip, §el-voto-se-cambia-se-borra-y-admite-comentario-en-down,
 * §un-turno-fallido-no-ofrece-pulgares.
 *
 * Optimistic vs confirmed (design.md D9): the thumbs show the vote OPTIMISTICALLY while
 * the PUT is in flight — derived from the mutation cache, not from component state —
 * and revert if it fails. Nothing is written to component state after the PUT
 * resolves, so a resolution after unmount cannot touch the panel; the hook-level
 * `onSettled` only touches the query cache.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, apiClient: vi.fn() };
});
vi.mock("@/lib/api/useQueryKnowledge");
vi.mock("@/lib/api/useConversationTurns", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/useConversationTurns")>();
  return { ...actual, useConversationTurns: vi.fn() };
});
vi.mock("@/lib/api/useLatestConversation");
vi.mock("@/lib/api/useConversations");

import { ApiError, apiClient } from "@/lib/api/client";
import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import { useConversationTurns } from "@/lib/api/useConversationTurns";
import { useLatestConversation } from "@/lib/api/useLatestConversation";
import { useConversations } from "@/lib/api/useConversations";
import { ChatPanel } from "@/components/organisms/ChatPanel";
import { IntlProvider } from "@/tests/unit/helpers/intl";
import type { ConversationDetail, ConversationTurn, TurnFeedback } from "@/types/api";

const UP = "Marcar como útil";
const DOWN = "Marcar como no relevante";
const CONFIRMATION = "Gracias, tu feedback nos ayuda a mejorar las respuestas";

function turn(id: string, feedback: TurnFeedback | null, answer: string | null = `respuesta ${id}`): ConversationTurn {
  return {
    id,
    hidden: false,
    feedback,
    turn_index: 0,
    question: `pregunta ${id}`,
    answer,
    confidence: 0.9,
    retrieval_agreement: 0.9,
    sources: [],
    usage: null,
    created_at: "2026-10-09T00:00:00Z",
  };
}

function detail(turns: ConversationTurn[]): ConversationDetail {
  return {
    id: "c-1",
    title: "conversación",
    updated_at: "2026-10-09T00:00:00Z",
    access_state: "ok",
    scope: { kind: "general", entries: [] },
    turns,
  };
}

let queryClient: QueryClient;

function mockQuery(overrides: Record<string, unknown> = {}) {
  vi.mocked(useQueryKnowledge).mockReturnValue({
    mutate: vi.fn(),
    isPending: false,
    isSuccess: false,
    data: undefined,
    error: null,
    reset: vi.fn(),
    abort: vi.fn(),
    streaming: null,
    ...overrides,
  } as unknown as ReturnType<typeof useQueryKnowledge>);
}

function renderPanel(data: ConversationDetail) {
  vi.mocked(useConversationTurns).mockReturnValue({
    data,
    isLoading: false,
    isError: false,
    refetch: vi.fn(),
  } as unknown as ReturnType<typeof useConversationTurns>);
  return render(<ChatPanel collectionId={null} conversationId="c-1" />, {
    wrapper: ({ children }) => (
      <QueryClientProvider client={queryClient}>
        <IntlProvider locale="es">{children}</IntlProvider>
      </QueryClientProvider>
    ),
  });
}

/** The PUTs the panel issued, as `[path, parsed body]`. */
function feedbackPuts(): [string, unknown][] {
  return vi
    .mocked(apiClient)
    .mock.calls.filter(([, init]) => (init as RequestInit | undefined)?.method === "PUT")
    .map(([path, init]) => [path, JSON.parse((init as RequestInit).body as string)]);
}

/** Echoes the persisted state, like the endpoint does. */
function echoPut() {
  vi.mocked(apiClient).mockImplementation(async (path: string, init?: RequestInit) => {
    const body = JSON.parse(String(init?.body)) as { value: string | null; comment?: string };
    const messageId = path.split("/messages/")[1].split("/")[0];
    return { message_id: messageId, value: body.value, comment: body.comment ?? null } as never;
  });
}

function deferredPut() {
  let reject!: (e: unknown) => void;
  let resolve!: (v: unknown) => void;
  vi.mocked(apiClient).mockImplementationOnce(
    () =>
      new Promise((res, rej) => {
        resolve = res;
        reject = rej;
      }) as never
  );
  const issued = () => expect(reject, "no feedback PUT was issued").toBeTypeOf("function");
  return {
    reject: (e: unknown) => {
      issued();
      reject(e);
    },
    resolve: (v: unknown) => {
      issued();
      resolve(v);
    },
  };
}

function pressed(name: string): string | null {
  return screen.getByRole("button", { name }).getAttribute("aria-pressed");
}

beforeEach(() => {
  vi.mocked(apiClient).mockReset();
  queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false }, queries: { retry: false } } });
  mockQuery();
  vi.mocked(useLatestConversation).mockReturnValue({
    data: null,
    isLoading: false,
  } as unknown as ReturnType<typeof useLatestConversation>);
  vi.mocked(useConversations).mockReturnValue({
    data: [],
    isLoading: false,
  } as unknown as ReturnType<typeof useConversations>);
});

afterEach(() => {
  vi.restoreAllMocks();
});

// ---------------------------------------------------------------------------
// 5.5 — useAnswerFeedback
// ---------------------------------------------------------------------------

describe("ChatPanel — persisted feedback (useAnswerFeedback)", () => {
  it("test_reload_restores_the_persisted_vote_from_the_turn", () => {
    renderPanel(detail([turn("m-1", { value: "down", comment: "incompleta" })]));
    expect(pressed(DOWN)).toBe("true");
    expect(pressed(UP)).toBe("false");
  });

  it("test_failed_feedback_put_reverts_the_optimistic_vote", async () => {
    const put = deferredPut();
    renderPanel(detail([turn("m-1", null)]));
    await userEvent.setup().click(screen.getByRole("button", { name: UP }));
    // Optimistic while in flight.
    expect(pressed(UP)).toBe("true");

    await act(async () => put.reject(new ApiError(404, "No encontrado")));

    await waitFor(() => expect(pressed(UP)).toBe("false"));
    expect(screen.getByRole("alert")).toHaveTextContent(/no se pudo guardar tu voto/i);
  });

  it("test_feedback_resolution_after_unmount_sets_no_state_and_shows_no_toast", async () => {
    const consoleError = vi.spyOn(console, "error");
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    const put = deferredPut();
    const { unmount } = renderPanel(detail([turn("m-1", null)]));
    await userEvent.setup().click(screen.getByRole("button", { name: UP }));

    unmount();
    await act(async () => put.reject(new ApiError(404, "No encontrado")));

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(consoleError).not.toHaveBeenCalled();
    // The cache still learns the truth: the hook-level settle path ran.
    expect(invalidate).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ["conversation", "c-1"] }));
  });

  it("test_vote_controls_are_disabled_while_that_turns_put_is_in_flight", async () => {
    deferredPut();
    renderPanel(detail([turn("m-1", null), { ...turn("m-2", null), turn_index: 1 }]));
    const [firstUp, secondUp] = screen.getAllByRole("button", { name: UP });
    await userEvent.setup().click(firstUp);

    const [firstUpAfter, secondUpAfter] = screen.getAllByRole("button", { name: UP });
    const [firstDown, secondDown] = screen.getAllByRole("button", { name: DOWN });
    expect(firstUpAfter).toBeDisabled();
    expect(firstDown).toBeDisabled();
    expect(secondUpAfter).not.toBeDisabled();
    expect(secondDown).not.toBeDisabled();
    expect(secondUp).toBe(secondUpAfter);
  });
});

// ---------------------------------------------------------------------------
// 5.6 — vote controls
// ---------------------------------------------------------------------------

describe("ChatPanel — vote controls", () => {
  it("test_thumb_click_sends_exactly_one_feedback_put", async () => {
    echoPut();
    renderPanel(detail([turn("m-1", null)]));
    await userEvent.setup().click(screen.getByRole("button", { name: UP }));

    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(1));
    expect(feedbackPuts()).toEqual([["/conversations/c-1/messages/m-1/feedback", { value: "up" }]]);
    expect(apiClient).toHaveBeenCalledTimes(1);
  });

  it("test_feedback_confirmation_is_withdrawn_when_the_put_fails", async () => {
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(404, "No encontrado"));
    renderPanel(detail([turn("m-1", null)]));
    await userEvent.setup().click(screen.getByRole("button", { name: DOWN }));

    await waitFor(() => expect(screen.queryByText(CONFIRMATION)).not.toBeInTheDocument());
    expect(pressed(DOWN)).toBe("false");
  });

  it("test_clicking_the_active_thumb_clears_the_vote", async () => {
    echoPut();
    renderPanel(detail([turn("m-1", { value: "up", comment: null })]));
    expect(pressed(UP)).toBe("true");
    await userEvent.setup().click(screen.getByRole("button", { name: UP }));

    await waitFor(() => expect(feedbackPuts()).toHaveLength(1));
    expect(feedbackPuts()[0][1]).toEqual({ value: null });
    await waitFor(() => expect(pressed(UP)).toBe("false"));
    expect(pressed(DOWN)).toBe("false");
  });

  it("test_down_offers_an_optional_comment_and_up_removes_it", async () => {
    echoPut();
    const user = userEvent.setup();
    renderPanel(detail([turn("m-1", null)]));
    expect(screen.queryByRole("textbox", { name: /comentario/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: DOWN }));
    const field = await screen.findByRole("textbox", { name: /comentario/i });
    await user.type(field, "faltó el paso 3");
    await user.click(screen.getByRole("button", { name: /enviar comentario/i }));
    await waitFor(() =>
      expect(feedbackPuts()).toContainEqual([
        "/conversations/c-1/messages/m-1/feedback",
        { value: "down", comment: "faltó el paso 3" },
      ])
    );

    await user.click(screen.getByRole("button", { name: UP }));
    await waitFor(() =>
      expect(feedbackPuts().at(-1)).toEqual(["/conversations/c-1/messages/m-1/feedback", { value: "up" }])
    );
    await waitFor(() =>
      expect(screen.queryByRole("textbox", { name: /comentario/i })).not.toBeInTheDocument()
    );
  });

  it("test_feedback_comment_over_1000_chars_cannot_be_sent", async () => {
    echoPut();
    renderPanel(detail([turn("m-1", { value: "down", comment: null })]));
    const field = screen.getByRole("textbox", { name: /comentario/i });
    fireEvent.change(field, { target: { value: "x".repeat(1001) } });

    const send = screen.getByRole("button", { name: /enviar comentario/i });
    expect(send).toBeDisabled();
    await userEvent.setup().click(send);
    expect(feedbackPuts()).toEqual([]);

    // Boundary: exactly 1000 is sendable.
    fireEvent.change(field, { target: { value: "x".repeat(1000) } });
    expect(screen.getByRole("button", { name: /enviar comentario/i })).not.toBeDisabled();
  });

  it("test_vote_buttons_are_hidden_on_failed_hidden_and_streaming_turns", () => {
    mockQuery({ isPending: true, streaming: { text: "respuesta en vuelo", sources: [] } });
    renderPanel(
      detail([
        turn("m-ok", null),
        { ...turn("m-failed", null, null), turn_index: 1 },
        {
          id: "m-hidden",
          hidden: true,
          feedback: null,
          turn_index: 2,
          question: null,
          answer: null,
          confidence: null,
          retrieval_agreement: null,
          sources: null,
          usage: null,
          created_at: "2026-10-09T00:00:00Z",
        },
      ])
    );
    // Anchors: the failed turn and the streaming answer ARE on screen.
    expect(screen.getByText("No se pudo generar una respuesta para esta pregunta.")).toBeInTheDocument();
    expect(screen.getByText("respuesta en vuelo")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: UP })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: DOWN })).toHaveLength(1);
  });
});
