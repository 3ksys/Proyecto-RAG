/**
 * ChatPanel.tsx — Connected organism: the core chat UI.
 *
 * Connects useQueryKnowledge hook to the pure presentation components.
 * This is the ONLY organism that reads from the hook — atoms/molecules are pure.
 *
 * Responsibilities:
 *   - Drives ChatComposer (submit -> useQueryKnowledge.mutate)
 *   - Shows the Spinner atom (role="status") in the "Procesando" row while isPending — the
 *     three animate-bounce dots this used to render are gone (Fase 4/WU-5, pulled forward
 *     from Fase 7/WU-7b so removing ChatComposer's own Spinner does not regress to zero
 *     role="status" elements; see design.md Decision 3's precedence rule)
 *   - Renders MessageBubble on success (answer + sources + confidence)
 *   - Shows error toast (role="alert") on ApiError or network failure
 *   - No-context case (confidence=0.0, sources=[]) renders answer + Baja badge (no error)
 *   - null confidence renders answer + Sin dato badge (no error)
 *   - Fase 7 (WU-7b), design.md Decisión 3/4/6/7:
 *     - mounts EmptyQueryState in the empty phase (Fase 5/WU-6's molecule)
 *     - owns ONE SourcesDrawer at the root (`openSources: { messageId, group? } | null`)
 *       — a Sheet is modal, so at most one can be open; every message's "Fundamentado en
 *       N fuentes ›" pill opens the SAME drawer, scoped to that message's own sources, and
 *       a citation chip `[n]` opens it on group `n` (fragmentos-en-panel-de-fuentes,
 *       la-cita-inline-abre-el-panel-en-su-grupo)
 *     - wires feedback to each message via `MessageBubble`'s `actions` prop as
 *       `AnswerFeedbackControls`. The vote is PERSISTED, not component state
 *       (streaming-e-hilo-de-conversacion): `useAnswerFeedback` PUTs it and derives what
 *       the thumbs show from the turn's own `feedback` plus the in-flight PUT
 *     - user question bubble uses `bg-accent`/`text-accent-foreground` (Decisión 7),
 *       not `bg-nav` — extracted into `UserQuestionBubble` so both render sites (the
 *       history bubble and the "Procesando" row's pending-question echo) share one
 *       definition, not two copies that could drift
 *     - (follow-up chips RETIRED by chat-shell-unificado — see the note above
 *       `UserQuestionBubble`)
 *     - `onContextChange` is REMOVED (design.md Decisión 3) — the sources drawer
 *       supersedes the old two-pane `DocumentsSidebar` context-highlighting UX this
 *       callback existed to feed. `ChatTwoPaneLayout.tsx` (deleted wholesale in Fase 8,
 *       before anything commits) stops forwarding it; see apply-progress.md.
 *   - Integration-level invariant this phase makes real: `AnswerFeedbackControls`' own
 *     role="status" confirmation (Decisión 7: persists indefinitely once voted) and the
 *     Spinner above (gated on `queryPhase === "processing"`) can now coexist once
 *     feedback is wired here — see `suppressConfirmation` below and
 *     `ChatPanel.test.tsx`'s integration test.
 *   - Bugfix (dev smoke test): "Nueva consulta" on the SAME route (`/chat` ->
 *     `/chat?new=1`) re-renders this component with a DIFFERENT `conversationId`
 *     prop but never remounts it — `activeConversationId` and `resumeAttemptedRef`
 *     now react to the prop CHANGING, not just to its value at mount (see the
 *     `conversationId` prop doc and the render-phase adjustment below it). Product
 *     decision: an unsent composer draft is DISCARDED on that transition (same
 *     behavior as Claude Code) — `ChatComposer` is keyed by the prop so remounting
 *     (and clearing its own uncontrolled input) happens exactly when the PROP
 *     changes, never when `activeConversationId` changes internally from a
 *     mutation response.
 *   - chat-url-canonicalization: adopting a conversation id internally is no longer
 *     the END of the story. `onConversationAdopted` announces the first adoption to
 *     the mounting page, which canonicalizes a `?new=1` tab to `/chat/{id}` (and
 *     which prefetches this conversation's turns before navigating, so the remount
 *     that navigation causes finds a warm cache instead of flashing a loading state).
 *     Routing stays entirely in the page: NO `/chat/...` URL is built in this file,
 *     and this component imports nothing from `next/navigation` — guarded by
 *     `test_chat_panel_contains_no_chat_route_literal`. This is what fixed the
 *     reported dead "Nueva consulta": on a `?new=1` tab that had already answered,
 *     the sidebar's fixed `href="/chat?new=1"` pointed at the URL the user was
 *     ALREADY on, so the prop never changed and the render-phase guard compared
 *     `null !== null`. Canonicalizing first turns every case into the cross-page-file
 *     remount that already worked.
 *
 * Spec: spinner-durante-loading, render-answer-y-sources-como-citaciones,
 *       caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo,
 *       api-error-rfc7807-dispara-toast, empty-state-renders-icon-copy-and-suggestion-chips,
 *       answer-sources-drawer-opens-without-new-fetch,
 *       source-drawer-card-exposes-rest-and-hover-focus-states,
 *       feedback-icon-controls-have-a-permanent-accessible-description,
 *       feedback-confirmation-is-an-announced-live-region-not-a-tooltip,
 *       user-question-bubble-uses-accent-token-pair
 */

"use client";

import { useState, useRef, useEffect, type RefObject } from "react";
import { useQueryKnowledge, type QueryInput } from "@/lib/api/useQueryKnowledge";
import { useConversationTurns } from "@/lib/api/useConversationTurns";
import { useAnswerFeedback } from "@/lib/api/useAnswerFeedback";
import { useLatestConversation } from "@/lib/api/useLatestConversation";
import { downloadSource } from "@/lib/api/sourceDownload";
import { ChatComposer } from "@/components/organisms/ChatComposer";
import { MessageBubble } from "@/components/molecules/MessageBubble";
import { Spinner } from "@/components/atoms/Spinner";
import { EmptyQueryState } from "@/components/molecules/EmptyQueryState";
import { SourcesDrawer } from "@/components/organisms/SourcesDrawer";
import { AnswerFeedbackControls } from "@/components/molecules/AnswerFeedbackControls";
import {
  AccessUnavailableNotice,
  NoAvailableScopeMessage,
  ScopeDegradedNotice,
} from "@/components/molecules/ChatAccessNotices";
import { chatQueryDraftStore } from "@/stores/chatQueryDraftStore";
import { chatNavigationIntentStore } from "@/stores/chatNavigationIntentStore";
import { deriveQueryPhase } from "@/lib/chat/queryPhase";
import { holdBackPartialCitation } from "@/lib/citations";
import type {
  ConversationDetailScope,
  ConversationScopeEntry,
  ConversationTurn,
  QueryResponse,
  QuerySource,
  QueryUsage,
  ScopeKind,
  ScopeNotice,
  TurnFeedback,
  VisibleConversationTurn,
} from "@/types/api";
import {
  GENERAL_SELECTION,
  fromPersistedScope,
  isSelectionSendable,
  type QuerySelection,
} from "@/lib/chat/querySelection";

/**
 * A conversation's persisted scope as the panel reads it: the detail's (whose entries
 * also carry `available`) or, for resume-latest before the detail lands, the listing
 * row's. Typed at the common shape so nothing can read availability off it.
 */
interface PersistedScope {
  kind: ScopeKind;
  entries: ReadonlyArray<ConversationScopeEntry>;
}

/**
 * What the chat routes' "Área de consulta" control needs from the panel (rebrand-tekiio-ui
 * B7, consulta-multi-area-coleccion D12): the scope of the conversation on screen — the
 * draft's for a new query, the persisted one for an existing conversation — and whether
 * it may change. The panel exposes state only; the page owns the control and the draft.
 */
export interface ChatScopeControlState {
  /** The draft's selection (new query) or the persisted scope (existing conversation). */
  selection: QuerySelection;
  /**
   * An existing conversation (P5): its scope is shown, never edited. True as soon as
   * the panel holds a conversation, including the one a `?new=1` tab just adopted.
   */
  readOnly: boolean;
  /**
   * The persisted entries' own area names, read off the row. An area revoked from
   * `area_access` keeps its name here, so it is never labelled "Área no disponible".
   */
  entryNames: ReadonlyArray<{ areaId: string; areaName: string }>;
  /**
   * The area ids of the DETAIL's entries with `available: false`
   * (`GET /conversations/{id}`), on `/chat/{id}` and on bare `/chat` resuming the
   * latest alike. Never read off a listing row, which carries no availability; empty
   * until the detail is loaded.
   */
  unavailableAreaIds: string[];
  isPending: boolean;
  /** An active conversation is attached (resumed, routed, or adopted from a reply). */
  hasConversation: boolean;
  /** False while an existing conversation's own scope is still loading. */
  isScopeResolved: boolean;
}

// ---------------------------------------------------------------------------
// No follow-up chips (chat-shell-unificado, decisión del usuario 2026-10-01).
// The transcript used to render a hardcoded FOLLOW_UP_PROMPTS set (three
// "conciliación bancaria" questions from Figma copy) under EVERY answer, derived
// from nothing in the conversation. Neither `QueryResponse` nor
// `ConversationTurn` carries a suggestions field, so there is nothing real to
// show: no chip renders after an answer. `FollowUpChips` survives for
// `EmptyQueryState`'s entry prompts, which are intentional. Generating real
// follow-ups is a backend follow-up of this change.
// ---------------------------------------------------------------------------

/** The bubble's own look, shared by the in-flow bubble and the pinned bar's compact one. */
const USER_QUESTION_BUBBLE_CLASSES =
  "max-w-xl rounded-m3-xl bg-secondary px-5 py-2.5 text-body-lg text-on-secondary-container";

/**
 * UserQuestionBubble — the secondary-container pill for a user's question.
 * Extracted so every render site (history, a failed turn, the pending-question
 * echo in the "Procesando" row) shares ONE definition — verifying one via
 * `test_user_question_bubble_uses_secondary_container_pair` verifies all.
 *
 * chat-shell-unificado (RELIABILITY-001): this in-flow bubble is ALWAYS plain
 * text shown in full, whatever the turn's pinned state. Pinning is drawn by
 * `PinnedQuestionBar`, an overlay; nothing about pinning may touch this
 * element, because any change to its in-flow height re-triggers scroll
 * anchoring (see `TranscriptTurn`).
 */
function UserQuestionBubble({ children }: { children: React.ReactNode }) {
  return <div className={USER_QUESTION_BUBBLE_CLASSES}>{children}</div>;
}

/**
 * PinnedQuestionBar — what the reader sees at the top of the transcript while a
 * turn is stuck: a full-width bar on the page backdrop (`bg-background`, so the
 * answer scrolling under it never shows through) holding a compact copy of the
 * bubble, clamped to two lines, that is a native `<button>` taking the reader
 * back to the turn's start.
 *
 * Accessible name: `Ir al inicio de la consulta: {question}` (RELIABILITY-002 —
 * a name without the question hid WHICH turn a screen-reader user was on). The
 * visible text is CSS generated content (`attr(data-question)`) on an
 * `aria-hidden` span: the label already carries the question, so it is not
 * announced twice, and the question's TEXT still exists once in the DOM (the
 * in-flow bubble) — find-in-page and copy meet it once.
 */
function PinnedQuestionBar({
  question,
  barRef,
  onGoToTurnStart,
}: {
  question: string;
  barRef: RefObject<HTMLDivElement>;
  onGoToTurnStart: () => void;
}) {
  return (
    <div
      ref={barRef}
      data-testid="transcript-turn-pinned-bar"
      className="pointer-events-auto sticky top-0 flex justify-end bg-background pb-2"
    >
      <button
        type="button"
        aria-label={`Ir al inicio de la consulta: ${question}`}
        onClick={onGoToTurnStart}
        className={`${USER_QUESTION_BUBBLE_CLASSES} text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring`}
      >
        <span
          aria-hidden="true"
          data-question={question}
          className="line-clamp-2 before:content-[attr(data-question)]"
        />
      </button>
    </div>
  );
}

function ProcessingRow() {
  return (
    <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
      <Spinner label="Procesando consulta..." />
      <span className="text-xs text-muted-foreground">Procesando…</span>
    </div>
  );
}

/**
 * The drawer key of the answer still streaming: it has no server id until `final`
 * (streaming-e-hilo-de-conversacion). Never a real turn id — those are UUIDs.
 */
const STREAMING_MESSAGE_ID = "__streaming__";

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

/**
 * TranscriptTurn — one turn of the transcript (the question and whatever answers
 * it), with the question PINNED at the top of the transcript while the reader is
 * inside the turn (chat-shell-unificado, unit 2; like VS Code / Claude Code chat).
 *
 * The pinning is pure CSS, drawn as an OVERLAY that takes no in-flow space:
 * an absolutely positioned track spans the whole turn (`absolute inset-0`), and
 * the bar inside it is `position: sticky; top: 0`. The track is the bar's
 * containing block, so the bar sticks while any part of the turn is under the
 * transcript's top edge and is pushed away by the turn's own bottom — the next
 * turn's bar then takes its place. No scroll listener exists for it. The track
 * is `pointer-events-none` (only the bar itself is hit-testable), `z-10` above
 * the turn's content; popovers and tooltips are portaled, so they stay above.
 *
 * Why an overlay (RELIABILITY-001). The question used to BE the sticky row and
 * shrink to two lines when it stuck. Changing an in-flow height inside the
 * scroller makes Chromium's scroll anchoring move `scrollTop` by exactly that
 * delta, which re-exposed the sentinel, which unstuck the row, which grew it
 * back — a loop on every frame with no input. Now sticking changes NOTHING in
 * flow: the in-flow bubble is always the same element with the same classes,
 * and the bar mounts inside an absolutely positioned box. `[overflow-anchor:
 * none]` on the track keeps the browser from ever choosing the overlay as its
 * scroll anchor.
 *
 * "Stuck" is a STATE the bar needs, read from an IntersectionObserver on a 1px
 * sentinel at the turn's top, rooted on the transcript: the turn is stuck when
 * the sentinel has left the transcript THROUGH ITS TOP — not intersecting AND
 * above the root's top, because a turn below the viewport is not intersecting
 * either. Without an IntersectionObserver (jsdom) the turn simply never sticks.
 *
 * Focus (RELIABILITY-003). The turn can unstick by any path — the bar's click,
 * PageUp, arrows, the auto-scroll, a turn above resizing — and all of them reach
 * this component through the observer. If focus is inside the bar at that
 * moment it moves to the turn BEFORE the bar unmounts, so a keyboard user is
 * never dropped on <body>.
 *
 * Nothing here scrolls: neither the wrapper nor the track is a scroller, so the
 * transcript stays the only one (`el-chat-tiene-un-solo-scroller`).
 */
function TranscriptTurn({
  question,
  scrollerRef,
  children,
}: {
  question: string;
  scrollerRef: RefObject<HTMLDivElement>;
  children: React.ReactNode;
}) {
  const turnRef = useRef<HTMLDivElement>(null);
  const sentinelRef = useRef<HTMLDivElement>(null);
  const barRef = useRef<HTMLDivElement>(null);
  const [isStuck, setIsStuck] = useState(false);

  useEffect(() => {
    const sentinel = sentinelRef.current;
    const root = scrollerRef.current;
    if (!sentinel || !root || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[entries.length - 1];
        if (!entry) return;
        const rootTop = entry.rootBounds?.top ?? root.getBoundingClientRect().top;
        const stuck = !entry.isIntersecting && entry.boundingClientRect.top < rootTop;
        // Rescue focus while the bar still exists: once it unmounts the
        // browser would already have moved focus to <body>.
        if (!stuck && barRef.current?.contains(document.activeElement)) {
          turnRef.current?.focus({ preventScroll: true });
        }
        setIsStuck(stuck);
      },
      { root, threshold: 0 }
    );
    observer.observe(sentinel);
    return () => observer.disconnect();
  }, [scrollerRef]);

  function goToTurnStart() {
    const scroller = scrollerRef.current;
    const turn = turnRef.current;
    if (!scroller || !turn) return;
    const top =
      scroller.scrollTop +
      (turn.getBoundingClientRect().top - scroller.getBoundingClientRect().top);
    // `Element.scrollTo` on the transcript, never `scrollIntoView` (it scrolls
    // every scrollable ancestor — see the auto-scroll effect in ChatPanel).
    scroller.scrollTo({ top, behavior: prefersReducedMotion() ? "auto" : "smooth" });
    // The bar goes away once the turn is unstuck; focusing the turn keeps a
    // keyboard user from being dropped on <body>.
    turn.focus({ preventScroll: true });
  }

  return (
    <div
      ref={turnRef}
      tabIndex={-1}
      data-testid="transcript-turn"
      className="relative flex flex-col gap-2 focus:outline-none"
    >
      <div
        ref={sentinelRef}
        aria-hidden="true"
        data-testid="transcript-turn-sentinel"
        className="pointer-events-none absolute inset-x-0 top-0 h-px"
      />
      <div
        data-testid="transcript-turn-pinned"
        className="pointer-events-none absolute inset-0 z-10 [overflow-anchor:none]"
      >
        {isStuck ? (
          <PinnedQuestionBar
            question={question}
            barRef={barRef}
            onGoToTurnStart={goToTurnStart}
          />
        ) : null}
      </div>
      <div data-testid="transcript-turn-question" className="flex justify-end">
        <UserQuestionBubble>{question}</UserQuestionBubble>
      </div>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

/**
 * ChatMessageResponse — the subset of a turn's response the transcript renders.
 * Deliberately narrower than `QueryResponse` (figma-conversation-domain, slice b):
 * a persisted `ConversationTurn` does NOT carry `conversation_id`/`message_id` (those
 * live on the turn's own `id`, tracked separately as `ChatMessage.id`), so a shared
 * shape lets one mapper serve both the live mutation response and server history.
 */
interface ChatMessageResponse {
  answer: string | null;
  sources: QuerySource[];
  confidence: number | null;
  retrieval_agreement?: number | null;
  usage: QueryUsage | null;
}

interface ChatMessage {
  hidden?: false;
  /**
   * The server-assigned turn id (string) — figma-conversation-domain, slice b.
   * Was `number` (`Date.now()`) before this slice; now either the persisted turn's
   * own `id` (server history) or the mutation response's `message_id` (a fresh turn).
   */
  id: string;
  question: string;
  response: ChatMessageResponse;
  /**
   * The PERSISTED vote (streaming-e-hilo-de-conversacion): the turn's own `feedback`
   * for server history, `null` for a turn this session just received. What the thumbs
   * SHOW is derived from it by `useAnswerFeedback.displayed`.
   */
  feedback: TurnFeedback | null;
  /**
   * The degradation notice of the response just received (D10). Not persisted, so a
   * turn loaded from history never carries one.
   */
  scopeNotice?: ScopeNotice | null;
}

/**
 * A turn the reader can no longer see (consulta-multi-area-coleccion, D8): it keeps
 * its place in the transcript, and nothing else — the server sent no content for it.
 */
interface HiddenTranscriptItem {
  hidden: true;
  id: string;
}

type TranscriptItem = ChatMessage | HiddenTranscriptItem;

function isHiddenItem(item: TranscriptItem): item is HiddenTranscriptItem {
  return item.hidden === true;
}

function turnToTranscriptItem(turn: ConversationTurn): TranscriptItem {
  return turn.hidden ? { hidden: true, id: turn.id } : turnToChatMessage(turn);
}

function turnToChatMessage(turn: VisibleConversationTurn): ChatMessage {
  return {
    id: turn.id,
    question: turn.question,
    feedback: turn.feedback,
    response: {
      answer: turn.answer,
      sources: turn.sources,
      confidence: turn.confidence,
      retrieval_agreement: turn.retrieval_agreement,
      usage: turn.usage,
    },
  };
}

/**
 * chat-query (access notices, §3): the degradation notice is NOT persisted, so a
 * refetch of the conversation — the one every vote triggers — rebuilds the transcript
 * from turns that do not carry it. A turn already on screen keeps its client-only
 * fields, matched by turn id; a turn the panel never received keeps none.
 */
function carryClientOnlyFields(
  previous: TranscriptItem[],
  rebuilt: TranscriptItem[]
): TranscriptItem[] {
  const notices = new Map<string, ScopeNotice>();
  for (const item of previous) {
    if (!isHiddenItem(item) && item.scopeNotice) notices.set(item.id, item.scopeNotice);
  }
  if (notices.size === 0) return rebuilt;
  return rebuilt.map((item) => {
    if (isHiddenItem(item)) return item;
    const scopeNotice = notices.get(item.id);
    return scopeNotice ? { ...item, scopeNotice } : item;
  });
}

function responseToChatMessage(question: string, data: QueryResponse): ChatMessage {
  return {
    id: data.message_id,
    question,
    feedback: null,
    scopeNotice: data.scope_notice,
    response: {
      answer: data.answer,
      sources: data.sources,
      confidence: data.confidence,
      retrieval_agreement: data.retrieval_agreement,
      usage: data.usage,
    },
  };
}

// ---------------------------------------------------------------------------
// Error message resolution
// ---------------------------------------------------------------------------

function is401(error: Error): boolean {
  const maybeApiErr = error as Error & { status?: unknown };
  return maybeApiErr.status === 401;
}

/**
 * The 403 of a follow-up whose persisted selection has NO available part left (P4,
 * `query-scope-selection`): its own problem `type`, distinct from the generic 403, so
 * the chat can explain it instead of echoing a server detail.
 */
export const SCOPE_REVOKED_PROBLEM_TYPE = "https://mobeats.io/problems/scope-revoked";

function isScopeRevoked(error: Error): boolean {
  const maybeApiErr = error as Error & { status?: unknown; type?: unknown };
  return (
    error.name === "ApiError" &&
    maybeApiErr.status === 403 &&
    maybeApiErr.type === SCOPE_REVOKED_PROBLEM_TYPE
  );
}

/**
 * An abort is the user's own intent ("Nueva consulta", leaving, the sidebar): never a
 * failure to show (chat-query §nueva-consulta-y-desmontaje-abortan-el-stream-en-vuelo).
 */
function isAbortError(error: Error): boolean {
  return error.name === "AbortError";
}

/**
 * The client stopped waiting and the server did not: the stream ended without a
 * terminal event, went silent past its idle window or lost its connection
 * (`streamInterrupted`), or the JSON transport's own time bound elapsed (`timeout`).
 * Both are structural markers, read without importing `lib/api`'s error classes.
 */
function isTurnKeptByTheServer(error: Error): boolean {
  const marked = error as Error & { streamInterrupted?: unknown; timeout?: unknown };
  return marked.streamInterrupted === true || marked.timeout === true;
}

/**
 * chat-query §un-corte-del-stream-avisa-y-recarga-sin-navegar: the server keeps going
 * and persists the turn, so this is NOT "it failed" — the hook already invalidated the
 * caches that will show it.
 */
const STREAM_INTERRUPTED_MESSAGE =
  "La respuesta se sigue generando y aparecerá en la conversación en unos instantes.";

/**
 * inventario-documentos-por-cliente: the toast copy of a failed document download
 * (voseo). Every denial is the SAME 404 (no existence oracle), so ONE message covers
 * "does not exist", "deleted" and "no access". A 429 words the wait from `Retry-After`
 * (surfaced by `downloadSource` as `problem.retry_after_s`) when the server sent it.
 */
const DOWNLOAD_NOT_AVAILABLE_MESSAGE = "No tenés acceso a este documento o ya no está disponible.";
/** A 503 is storage failing AFTER the access check passed: retryable, and the server `detail` is English. */
const DOWNLOAD_UNAVAILABLE_MESSAGE =
  "No pudimos traer el documento ahora. Probá de nuevo en unos minutos.";

function resolveDownloadErrorMessage(error: Error): string {
  const apiErr = error as Error & { status?: number; problem?: { retry_after_s?: unknown } };
  if (apiErr.status === 404) return DOWNLOAD_NOT_AVAILABLE_MESSAGE;
  if (apiErr.status === 503) return DOWNLOAD_UNAVAILABLE_MESSAGE;
  if (apiErr.status === 429) {
    const seconds = apiErr.problem?.retry_after_s;
    const wait =
      typeof seconds === "number" && seconds > 0
        ? `en ${seconds} ${seconds === 1 ? "segundo" : "segundos"}`
        : "en un rato";
    return `Hiciste muchas descargas seguidas. Probá de nuevo ${wait}.`;
  }
  return resolveErrorMessage(error);
}

function resolveErrorMessage(error: Error): string {
  if (isTurnKeptByTheServer(error)) return STREAM_INTERRUPTED_MESSAGE;
  if (error.name === "ApiError") {
    const apiErr = error as Error & { detail?: string; status?: number };
    return apiErr.detail ?? error.message;
  }
  return "Error de conexión. Intentá de nuevo.";
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

interface ChatPanelProps {
  /**
   * The collection the question is asked FROM, or `null` when the person has none.
   *
   * WIDENED TO `| null` BY A5, and that is the whole change: the value is NOT a
   * precondition of anything here (`las-rutas-de-chat-no-se-gatean-con-una-coleccion-
   * seleccionada`). It decides nothing about the request — `/query`'s body does not
   * carry it, the turn load is keyed `['conversation', conversationId]`, and the
   * post-answer invalidation is the complete `["conversations"]` prefix. Its ONE live
   * use is `mutate({ collection_id: collectionId, … })`, from which it reaches
   * `variables.collection_id` and then `onConversationAdopted`'s second argument, as the
   * identity of the context that ISSUED a late answer.
   *
   * `null` rather than `""`: an empty-set titleholder genuinely HAS no collection, and
   * `""` is the dishonest sentinel A3 removed from the call sites. Passing it here
   * would make the page's issuing-context comparison read `"" !== null` and bail on
   * the very user this widening exists for.
   */
  collectionId: string | null;
  /**
   * The conversation to load. `undefined` (prop omitted) means "resume the most
   * recently updated conversation" (D2, `bare-chat-resumes-latest-conversation`) —
   * `useLatestConversation` resolves it. `null` explicitly means "no conversation,
   * start a fresh one" (figma-conversation-domain, slice b). Optional so slice (a)
   * stays additive — existing callers that pass only `collectionId` keep working.
   *
   * Adopted into `activeConversationId` both at mount AND whenever this prop's
   * VALUE changes on an already-mounted instance (bugfix, dev smoke test) — a
   * parent re-render that keeps the SAME prop value must still NOT clobber a
   * conversation this panel already adopted internally from a mutation response;
   * see the render-phase adjustment right below `resumeAttemptedRef`.
   */
  conversationId?: string | null;
  /**
   * Announces the FIRST server-assigned conversation id this panel adopts that it
   * was not already attached to (chat-url-canonicalization). This panel keeps owning
   * conversation STATE and stays ignorant of route shapes — no `/chat/{id}` URL is
   * ever built here; the mounting PAGE decides whether an adoption should become a
   * URL change, because only the page knows which route it is.
   *
   * Fires at most once per adopted conversation. A follow-up turn returns the SAME
   * `conversation_id`, and re-announcing it would make the page prefetch and
   * re-navigate on every single answer.
   *
   * The SECOND argument is the project the `/query` mutation was ISSUED with, and it
   * is what lets the page decide whether the announcement is still actionable. It
   * cannot be read from this component's own `collectionId` prop at announcement time: a
   * `CollectionSelector` switch RE-RENDERS this panel (the page puts no `key` on it), the
   * in-flight mutation survives, and TanStack then invokes the LATEST render's
   * `onSuccess` (`useMutation.js:20-21` -> `mutationObserver.js:34-35` ->
   * `mutation.js:123`) — so the prop would already be the project the user switched
   * TO. It comes from the mutation's own `variables` instead, which TanStack captures
   * once per mutation and never rewrites.
   *
   * Optional, so existing callers that pass only `collectionId` (and
   * `/chat/{id}`, which is already canonical) keep working untouched.
   *
   * The FOURTH argument is the draft that issued the first turn (`issuing_draft_id`,
   * design.md D14), so the page can re-check it against the CURRENT draft on both
   * sides of its prefetch `await`. `null` when the panel was given no `draftId`.
   */
  onConversationAdopted?: (
    conversationId: string,
    collectionId: string | null,
    attachProjectId: string | null,
    issuingDraftId: string | null
  ) => void;
  /**
   * The selection of a NEW query — the draft (`chatQueryDraftStore`, design.md D13)
   * the page owns. Read ONLY while this panel holds no conversation: once one exists
   * its scope is the persisted one (general-query-scope
   * §el-scope-de-conversacion-es-un-valor-persistido), shown read-only, and a
   * follow-up sends no scope at all. Defaults to General.
   */
  selection?: QuerySelection;
  /**
   * The identity of the new-query INTENT this panel was mounted for (D13/D14). Sent as
   * the first turn's client-only `issuing_draft_id`; the hook-level `onSuccess`
   * compares it against `chatQueryDraftStore.getState().draftId` at resolve time.
   * Omitted by routes that never start a draft (`/chat/{id}`).
   */
  draftId?: string;
  /**
   * The personal project the "Nueva consulta para este proyecto" bar wants the
   * resulting conversation grouped into (nueva-consulta-en-proyecto-personal).
   * Only for a BRAND-NEW, DETACHED conversation: read only when
   * `conversationId === null` (the `?new=1`
   * intent). A follow-up turn on an already-adopted conversation, or one
   * resumed/routed to explicitly, never re-attaches — the grouping is a
   * one-time act tied to activating the bar, not a persisted per-turn value.
   */
  attachProjectId?: string | null;
  /**
   * Renders the routes' top row (rebrand-tekiio-ui B7) from the panel's scope state —
   * see `ChatScopeControlState`. Optional: the panel renders no row without it.
   */
  renderScopeControl?: (state: ChatScopeControlState) => React.ReactNode;
}

export function ChatPanel({
  collectionId,
  conversationId,
  onConversationAdopted,
  selection = GENERAL_SELECTION,
  draftId,
  attachProjectId = null,
  renderScopeControl,
}: ChatPanelProps) {
  const [history, setHistory] = useState<TranscriptItem[]>([]);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  // frontend-app-shell §el-chat-tiene-un-solo-scroller: the transcript is the ONLY
  // element that scrolls, and scrolling it to its end moves nothing else.
  const transcriptRef = useRef<HTMLDivElement>(null);
  // TanStack's hook-level `onSuccess` lives in the mutation, not in this
  // component, so it still fires when the answer lands after the user left the
  // chat. Read there to do nothing for a panel that is gone.
  const isMountedRef = useRef(false);
  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  // inventario-documentos-por-cliente: one AbortController PER download, all aborted when
  // the panel unmounts (la-descarga-desde-el-chat-se-cancela-al-desmontar). Deliberately
  // not `useMutation`: its hook-level `onSuccess` outlives the component and its per-call
  // callbacks are dropped by the next `mutate`. `downloadSource` re-checks `signal.aborted`
  // before it creates the object URL, so a body that arrives after unmount saves nothing.
  const downloadControllersRef = useRef<Set<AbortController>>(new Set());
  useEffect(() => {
    const controllers = downloadControllersRef.current;
    return () => {
      controllers.forEach((controller) => controller.abort());
      controllers.clear();
    };
  }, []);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  function handleDownloadSource(sourceId: string) {
    const controller = new AbortController();
    downloadControllersRef.current.add(controller);
    setDownloadError(null);
    downloadSource(sourceId, controller.signal)
      .catch((err: unknown) => {
        // An abort is the panel going away, never a failure to show; a 401 already
        // cleared the session (AuthGuard redirects).
        const error = err instanceof Error ? err : new Error(String(err));
        if (controller.signal.aborted || isAbortError(error) || is401(error)) return;
        setDownloadError(resolveDownloadErrorMessage(error));
      })
      .finally(() => {
        downloadControllersRef.current.delete(controller);
      });
  }

  // Fase 7 (WU-7b) — one drawer for every message (design.md Decisión 4). The vote is
  // not state of this component: it lives on the server turn (`useAnswerFeedback`).
  // figma-conversation-domain, slice b: keyed by the STRING turn id (server-assigned),
  // not the old `Date.now()` number.
  // `group` is set when a citation chip opened the drawer (the drawer focuses it);
  // the pill opens it without one.
  const [openSources, setOpenSources] = useState<{ messageId: string; group?: number } | null>(
    null
  );

  // figma-conversation-domain, slice b (D2/query-request-response-carries-...): the
  // conversation this panel session is attached to. `undefined` conversationId prop
  // means "resume latest" (resolved below); an explicit prop value (including `null`)
  // is adopted once and then owned internally — later parent re-renders with the same
  // prop must NOT clobber a conversation adopted from a mutation response. `null`
  // itself is how a caller detaches the panel from any conversation (figma-
  // conversation-chrome: the `?new=1` route intent passes it explicitly,
  // conversation-route-intent-resolves-panel-state).
  const shouldResumeLatest = conversationId === undefined;
  // PR3c: no `collectionId`. The person's most recent conversation may belong to
  // another area or to General mode, and a collection-filtered listing makes it
  // unresolvable. `shouldResumeLatest` still gates whether the result is ADOPTED
  // (below) — it just no longer gates the fetch.
  const latestConversationQuery = useLatestConversation();
  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    shouldResumeLatest ? null : conversationId ?? null
  );
  const resumeAttemptedRef = useRef(false);

  // Bugfix (dev smoke test): the `useState` initializer above only runs once, at
  // mount — it adopts `conversationId` but never notices the PROP changing on an
  // already-mounted instance. `/chat` -> `/chat?new=1` is exactly that case (same
  // page file, only `searchParams` change, so `ChatPanel` re-renders without
  // remounting); `/chat/<id>` -> `/chat?new=1` happened to work, but only because
  // those are two DIFFERENT page files, so Next remounts this component — an
  // accident of routing, not a property of this component.
  //
  // Tracking the previous PROP (not `activeConversationId`, which this panel also
  // owns internally after a mutation response) and comparing during render is
  // React's documented "adjusting state when a prop changes" pattern — it adopts
  // the new prop exactly when it differs, without an extra effect-driven render
  // that would flash the stale conversation for one paint. A re-render with the
  // SAME prop value leaves `activeConversationId` untouched, which is exactly the
  // "adopt once" guarantee the prop doc above describes — this only adds a reaction
  // to the prop CHANGING, it does not weaken that guarantee.
  // RESI-001, fifth path. Which conversations did THIS panel create during
  // THIS session? For those the scope is not a pending read: it is the value
  // this panel computed and the server accepted when it answered. For every
  // other conversation -- one reached by URL, or resolved by resume-latest --
  // the scope is only knowable by reading the row, and an unresolved row must
  // stop a submit rather than silently default to General.
  //
  // A ref and not state: it is read during render right after `onSuccess`
  // already scheduled a re-render via `setActiveConversationId`, and on its own
  // it must never cause one.
  const conversationCreatedHereRef = useRef<string | null>(null);
  // The selection that conversation was created with — what the server accepted, and
  // what its read-only selector shows until (or unless) its own row is read.
  const createdSelectionRef = useRef<QuerySelection>(GENERAL_SELECTION);

  const [prevConversationIdProp, setPrevConversationIdProp] = useState(conversationId);
  if (conversationId !== prevConversationIdProp) {
    setPrevConversationIdProp(conversationId);
    setActiveConversationId(shouldResumeLatest ? null : conversationId ?? null);
    // RESI-001, fifth path: the transcript belongs to the conversation the prop
    // NAMED, so a prop change invalidates it. Clearing it here, at the prop
    // change, is the only place that sees the transition:
    //   - the seeding effect below cannot. It clears only when
    //     `activeConversationId === null`, and A -> B leaves it non-null; with a
    //     fresh cache key `turnsQuery.data` is `undefined` (`useConversationTurns`
    //     declares no `placeholderData`), so it enters NO branch and `history`
    //     silently keeps A's turns.
    //   - an effect keyed on `activeConversationId` would be WRONG: that id also
    //     changes when the mutation adopts the server-assigned id, and clearing
    //     there would erase the answer `onSuccess` just appended.
    // Left stale, A's turns kept `historyLength > 0`, which wins over
    // `isHistoryError` in `deriveQueryPhase` -- so a FAILED fetch for B read as
    // "answered": composer enabled, no alert, `resolvedConversationRow`
    // undefined, and the submit went out as `conversation_id: B` with
    // `scope_kind: "general"` while the screen still showed A's transcript.
    setHistory([]);
    // Same reason as `history`: the panel is no longer on the conversation it
    // created, so that provenance says nothing about the one it just adopted.
    conversationCreatedHereRef.current = null;
    // The prop change re-opens the resume-latest question too: `resumeAttemptedRef`
    // must not stay permanently spent from the FIRST time this panel ever resumed,
    // or leaving `?new=1` back to bare `/chat` would never resume-latest again
    // (the second bugfix — same root cause: a guard reacting to a VALUE, not to
    // the prop CHANGING).
    resumeAttemptedRef.current = false;
  }

  // Adopt the resolved latest conversation exactly once per resume attempt (D2).
  // Guarded by a ref (not `activeConversationId === null`) rather than re-running
  // on every render of `latestConversationQuery.data`.
  useEffect(() => {
    if (
      shouldResumeLatest &&
      !resumeAttemptedRef.current &&
      latestConversationQuery.data !== undefined
    ) {
      resumeAttemptedRef.current = true;
      if (latestConversationQuery.data) {
        setActiveConversationId(latestConversationQuery.data.id);
      }
    }
  }, [shouldResumeLatest, latestConversationQuery.data]);

  // A3: the turn load is addressed by the conversation id ALONE. `collectionId` is
  // still a prop of this panel for other reasons — the mutation's cache key and
  // the identity of the issuing context for a late answer — and it MUST NOT be
  // used to build this URL.
  const turnsQuery = useConversationTurns(activeConversationId);
  // streaming-e-hilo-de-conversacion: the vote is persisted (PUT
  // /conversations/{id}/messages/{mid}/feedback) — see `useAnswerFeedback` for why the
  // display is optimistic AND derived, never component state.
  const answerFeedback = useAnswerFeedback(activeConversationId);

  // ---------------------------------------------------------------------------
  // general-query-scope §el-scope-de-conversacion-es-un-valor-persistido — the
  // scope of an EXISTING conversation MUST be read from its own persisted row,
  // never derived from the URL, from a label, or from anything else. The
  // `scopeKind`/`areaId` PROPS above are ONLY the preselection for a brand-new,
  // detached conversation (`conversationId === null`, the `?new=1` intent) —
  // there is no row to read yet in that case, so the props are the honest
  // source. For the other two panel shapes there IS a row, and it is read
  // WITHOUT any new backend endpoint:
  //   - resume-latest (`conversationId === undefined`): `useLatestConversation`
  //     is already called above for D2's own purpose (resolving which id to
  //     adopt) and its `data` IS that exact conversation's row — reading
  //     `scope_kind`/`scope_entries` off it is not an extra fetch. It is only the
  //     placeholder until the detail below loads (see "Availability" further down).
  //   - an explicit existing conversation (`/chat/{id}`, a string prop): read
  //     off `turnsQuery.data` (`GET /conversations/{id}`, widened to carry
  //     `scope_kind`/`area_id` alongside the turns) instead of the person-
  //     history LISTING cache (`useConversations()`). The listing cache is
  //     populated by the always-mounted sidebar so it is USUALLY warm, but
  //     "usually" is exactly the defect: a direct `/chat/{id}` visit (bookmark,
  //     pasted link, refresh) can submit before that unrelated fetch settles,
  //     and an unresolved lookup silently reads as General. `turnsQuery` is
  //     the SAME fetch this very panel already awaits to seed the transcript
  //     (`isHistoryLoading` below), so sourcing the scope from it means the
  //     composer is disabled for exactly as long as the scope is unknown —
  //     the window does not narrow, it closes.
  //
  // consulta-multi-area-coleccion: the persisted scope is General or an ordered
  // selection of area entries — a listing row carries it as `scope_kind` +
  // `scope_entries`, the detail as `scope` — and either is read into ONE
  // `QuerySelection`. A follow-up no longer SENDS it (`useQueryKnowledge` drops the
  // scope whenever `conversation_id` is set; the server re-authorizes the persisted
  // one), but it is still what the "Área de consulta" control shows.
  //
  // Availability (`entries[].available`) exists ONLY on the detail: it is computed on
  // each read with the reader's profile, and a listing row does not carry it. So the
  // detail is THE source of the persisted scope on both routes once it is loaded —
  // `turnsQuery` is keyed by `activeConversationId`, which resume-latest sets to the
  // row's own id, so it is the same conversation. The listing row is only a
  // placeholder for the kind and the entry names until that detail lands; it is never
  // read for availability (reading it there marked nothing and never shut the
  // composer on bare `/chat`).
  const latestRow = latestConversationQuery.data;
  const detailScope: ConversationDetailScope | undefined = turnsQuery.data?.scope;
  const listingPlaceholderScope: PersistedScope | undefined =
    shouldResumeLatest && latestRow
      ? { kind: latestRow.scope_kind, entries: latestRow.scope_entries }
      : undefined;
  const resolvedPersistedScope: PersistedScope | undefined =
    detailScope ?? listingPlaceholderScope;
  const isDetachedNewConversation = conversationId === null;
  // consulta-multi-area-coleccion: with no conversation the scope is the DRAFT's (the
  // `selection` prop); with one it is the persisted scope, read-only — or, for the
  // conversation this panel just created and whose row is not read yet, the selection
  // the server accepted for it.
  const isNewQuery = activeConversationId === null;
  const effectiveSelection: QuerySelection = isNewQuery
    ? selection
    : resolvedPersistedScope
      ? fromPersistedScope(resolvedPersistedScope.kind, resolvedPersistedScope.entries)
      : activeConversationId === conversationCreatedHereRef.current
        ? createdSelectionRef.current
        : GENERAL_SELECTION;
  const persistedEntries = isNewQuery ? [] : (resolvedPersistedScope?.entries ?? []);
  // Availability is read off the DETAIL only (see above): empty until it loads.
  const detailEntries = isNewQuery ? [] : (detailScope?.entries ?? []);
  const unavailableAreaIds = detailEntries
    .filter((entry) => !entry.available)
    .map((entry) => entry.area_id);
  // P4 (design.md D10): a selection with NO available entry left would be rejected, so
  // the composer shuts with the clear message. General is never shut: it re-authorizes
  // on every question, even for a reader who is `blocked`.
  const hasNoAvailableEntry =
    !isNewQuery &&
    detailScope?.kind === "selection" &&
    detailEntries.length > 0 &&
    detailEntries.every((entry) => !entry.available);
  // `turnsQuery` is keyed by the conversation id, so a blocked read of ANOTHER
  // conversation can never land here.
  const isBlocked = !isNewQuery && turnsQuery.data?.access_state === "blocked";
  // nueva-consulta-en-proyecto-personal — gated the same way as scope/area
  // above: only a brand-new, detached conversation may carry a grouping
  // intent. A resumed or explicitly-routed conversation was already grouped
  // (or not) by whatever created it; re-attaching on every follow-up would
  // not be wrong (the PUT is idempotent) but is not what this prop is for.
  const effectiveAttachProjectId: string | null = isDetachedNewConversation
    ? attachProjectId
    : null;

  // RESI-001, fifth path -- the STRUCTURAL half of the fix above. Clearing
  // `history` removes the one state that made a failed fetch read as
  // "answered"; this makes "the conversation's own scope is unresolved"
  // unrepresentable at submit time, for EVERY caller, instead of relying on
  // each phase having gated correctly.
  //
  // The earlier round discarded this guard as overloaded, and the discard was
  // wrong: `resolvedConversationRow === undefined` is ambiguous only in the
  // ABSTRACT. Conditioned on the two clauses below it is not.
  //   - `activeConversationId !== null` excludes resume-latest against an empty
  //     project, where `latestConversationQuery.data` is legitimately `null`
  //     and there is no conversation to have a scope in the first place.
  //   - the provenance check is load-bearing, not defensive. A conversation
  //     this panel created has no row to wait for: the scope it carries is the
  //     one this panel computed and the server accepted.
  //
  // The provenance is checked against the REF and not against
  // `isDetachedNewConversation` (`conversationId === null`), which is what the
  // first attempt used and which was WRONG. Bare `/chat` is resume-latest, so
  // the prop is `undefined`, not `null`, and against a project with no
  // conversations `latestConversationQuery.data` stays `undefined` forever:
  // the panel would answer its first question, adopt the server id, and then
  // wedge its own composer shut for the rest of the session. Two tests caught
  // it (`test_feedback_confirmation_and_processing_spinner_together_never_
  // exceed_one_role_status`, `test_clicking_a_messages_pill_opens_drawer_with_
  // only_that_messages_sources`), and they were right: it was a regression,
  // not a stale fixture.
  //
  // What remains is exactly: there IS a conversation, this panel did not
  // create it, and its row is unresolved.
  const isConversationScopeUnresolved =
    activeConversationId !== null &&
    activeConversationId !== conversationCreatedHereRef.current &&
    resolvedPersistedScope === undefined;

  // Seed/replace the visible history from the server (conversation-turns-load-from-
  // server-on-mount). No active conversation -> empty transcript (covers both the
  // brand-new-panel case and the `?new=1` detach intent, conversation-route-intent-
  // resolves-panel-state — this effect clears `history` whenever `activeConversationId`
  // becomes `null`, regardless of why).
  useEffect(() => {
    if (activeConversationId === null) {
      setHistory([]);
      return;
    }
    if (turnsQuery.data) {
      const serverTurns = turnsQuery.data.turns;
      setHistory((previous) => carryClientOnlyFields(previous, serverTurns.map(turnToTranscriptItem)));
    }
  }, [activeConversationId, turnsQuery.data]);

  // history-loading-phase-suppresses-empty-state: while resuming, the latest-
  // conversation lookup is the initial load; once a conversation id is known (or was
  // given explicitly), the turns fetch is.
  const isHistoryLoading =
    shouldResumeLatest && activeConversationId === null
      ? latestConversationQuery.isLoading
      : turnsQuery.isLoading;

  // RESI-001 — a failed history/scope fetch is a THIRD state, not a degenerate
  // "empty". `isHistoryLoading` flipping to `false` on a FAILED request (403,
  // 500, timeout) looks identical, from this component's point of view, to it
  // flipping `false` on a genuinely EMPTY one: `resolvedConversationRow` below
  // reads `undefined` either way, and `effectiveScopeKind` silently defaults
  // to "general" with nothing telling the user their (possibly Area-scoped)
  // conversation failed to load. Mirrors `isHistoryLoading`'s own ternary —
  // the SAME query resolves both the loading and the error state, so the two
  // can never silently diverge into a branch this reads from the wrong query.
  const isHistoryError =
    shouldResumeLatest && activeConversationId === null
      ? latestConversationQuery.isError
      : turnsQuery.isError;

  /**
   * Is a resolution of the mutation issued with `variables` still this screen's to act
   * on? Shared by `onSuccess` and `onInterrupted`, which are both hook-level and so can
   * run after the panel unmounted or moved on.
   */
  function belongsToThisScreen(variables: QueryInput): boolean {
    // Unmounted: no state to update, nothing to scroll, and no adoption to
    // announce — the page that would act on it is gone too (its own handler
    // bails on the same condition).
    if (!isMountedRef.current) return false;
    // chat-query §la-respuesta-del-primer-turno-no-escribe-la-seleccion-de-otra-
    // pantalla. The answer belongs to the conversation this panel held when the
    // question was ISSUED (`variables`); if the panel is on another one now, it is
    // not this screen's to append, adopt or navigate on.
    if (variables.conversation_id !== activeConversationId) return false;
    // D14: and a first turn belongs to the draft that issued it. Compared against
    // the CURRENT draft (`getState()`), never a value captured in this closure: a
    // "Nueva consulta" or a home card in between started another intent. The
    // `["conversations"]` invalidation already ran in the hook, so the sidebar
    // still lists the conversation the late answer created.
    return (
      variables.issuing_draft_id === undefined ||
      variables.issuing_draft_id === chatQueryDraftStore.getState().draftId
    );
  }

  /**
   * query-request-response-carries-conversation-and-message-id: adopt the
   * server-assigned conversation id for every subsequent turn in this session.
   *
   * chat-url-canonicalization: an adoption is only worth announcing when it
   * ATTACHES this panel to a conversation it was not already on. Comparing
   * against `activeConversationId` (not against the prop) is what makes this
   * fire exactly once: TanStack reads the callbacks from a mutable options ref on
   * every render, so this closure sees the current value, and by the second turn
   * the ids are equal. Announcing on every turn instead would have the page
   * prefetch and re-navigate after every answer.
   */
  function adoptConversation(conversationId: string, variables: QueryInput) {
    const isNewAttachment = conversationId !== activeConversationId;
    // Unconditional, and NOT gated on `isNewAttachment`: the server answering is
    // the proof that this panel wrote to this conversation with a scope the
    // server accepted, which is exactly what `isConversationScopeUnresolved`
    // needs to know. Gating it on the attachment would leave the flag unset for
    // the second and later turns of a conversation reached by URL, which is the
    // opposite of the truth.
    if (isNewAttachment) createdSelectionRef.current = variables.selection ?? GENERAL_SELECTION;
    conversationCreatedHereRef.current = conversationId;
    setActiveConversationId(conversationId);
    if (isNewAttachment) {
      // `variables.collection_id`, NOT the `collectionId` prop: this closure is the
      // LATEST render's, so after a mid-query project switch the prop is already
      // the project the user switched TO, while `variables` still holds the one
      // this mutation was issued with. See the prop's own doc above.
      onConversationAdopted?.(
        conversationId,
        variables.collection_id,
        variables.attach_project_id ?? null,
        variables.issuing_draft_id ?? null
      );
    }
  }

  const { mutate, isPending, error, streaming, abort } = useQueryKnowledge({
    onSuccess(data, variables) {
      if (!belongsToThisScreen(variables)) return;
      if (pendingQuestion) {
        setHistory((prev) => [
          ...prev,
          responseToChatMessage(pendingQuestion, data),
        ]);
        setPendingQuestion(null);
      }
      adoptConversation(data.conversation_id, variables);
    },
    // chat-query §un-corte-del-stream-avisa-y-recarga-sin-navegar (RELIABILITY-002): a
    // FIRST question cut after `meta` adopts the conversation the server keeps writing
    // — otherwise the next question would open a second conversation and split the
    // thread. The stream is already over, so the canonicalizing navigation the page
    // derives from the adoption cannot unmount a LIVE stream (what "canonicalize only
    // on `final`" protects). A follow-up is already on its conversation, and a cut
    // before `meta` names none: neither adopts.
    onInterrupted(announcedConversationId, variables) {
      if (announcedConversationId === null || variables.conversation_id !== null) return;
      if (!belongsToThisScreen(variables)) return;
      adoptConversation(announcedConversationId, variables);
    },
  });

  // chat-query §nueva-consulta-y-desmontaje-abortan-el-stream-en-vuelo — the panel
  // moving to ANOTHER conversation without remounting (`/chat/A` -> `/chat/B`, the same
  // page file) stops the stream of the one it leaves. The cleanup runs on exactly that:
  // a change of the `conversationId` PROP (and on unmount, where the hook's own cleanup
  // aborts too — aborting twice is a no-op). "+ Nueva consulta" needs nothing here: it
  // starts a new draft and the page remounts this panel (`key={draftId}`).
  useEffect(() => () => abort(), [conversationId, abort]);

  // ...and the sidebar link to the conversation ALREADY on screen, which changes no
  // route at all: the click announces the intent (`chatNavigationIntentStore`), and if it
  // names this conversation the stream in flight is aborted and the pending question
  // dropped. The turn is not lost — the server persists it, and the hook's abort path
  // invalidates the caches that will show it.
  const activeConversationIdRef = useRef(activeConversationId);
  activeConversationIdRef.current = activeConversationId;
  useEffect(
    () =>
      chatNavigationIntentStore.subscribe((intent, previous) => {
        if (intent.nonce === previous.nonce) return;
        if (intent.conversationId === null) return;
        if (intent.conversationId !== activeConversationIdRef.current) return;
        abort();
        setPendingQuestion(null);
      }),
    [abort]
  );

  // turn-conflict-shows-generic-toast-and-refetches: a 409 (concurrent-writer race on
  // turn_index, D3) reuses the existing generic toast (no special-cased UI) and MUST
  // refetch the active conversation's turns so the other writer's turn appears.
  useEffect(() => {
    const status = (error as (Error & { status?: number }) | null)?.status;
    if (status === 409) {
      turnsQuery.refetch();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [error]);

  // Scroll the transcript to its end when history grows or while pending.
  // `Element.scrollTo` on the transcript, NEVER `scrollIntoView`: the latter
  // scrolls EVERY scrollable ancestor, and it is what moved the page and lost
  // the chat. Smooth, as before. Unmounted, the effect does not run and the ref
  // is null.
  useEffect(() => {
    const transcript = transcriptRef.current;
    transcript?.scrollTo({ top: transcript.scrollHeight, behavior: "smooth" });
  }, [history, isPending]);

  // Transcript phase — DERIVED, not stored (design.md Decision 3): gates the
  // "Procesando" row so exactly one role="status" exists while isPending, regardless
  // of pendingQuestion, and gates the empty phase's EmptyQueryState below. Also gates
  // the "loading" phase (history-loading-phase-suppresses-empty-state) so the empty
  // state never flashes while the initial server-loaded history fetch is in flight.
  const queryPhase = deriveQueryPhase({
    historyLength: history.length,
    isPending,
    isHistoryLoading,
    isHistoryError,
  });

  function handleSubmit(question: string) {
    // RESI-001, fifth path. Several call sites reach this function -- the
    // composer (`onSubmit`), `EmptyQueryState`'s suggestion chips, and the retry
    // button on a failed turn (the after-answer `FollowUpChips` was a fourth until
    // chat-shell-unificado) -- and only ONE of them sits behind the composer's
    // `disabled`. Gating HERE is what makes the property hold for all of them
    // instead of for the one, which is precisely where the previous round's
    // phase-by-phase reasoning had its hole.
    if (isConversationScopeUnresolved) return;
    setPendingQuestion(question);
    mutate({
      collection_id: collectionId,
      question,
      conversation_id: activeConversationId,
      // Only a NEW query carries a scope (the draft's selection) and the draft that
      // issued it. A follow-up sends NO scope: the server reads and re-authorizes the
      // persisted one (consulta-multi-area-coleccion).
      ...(isNewQuery ? { selection: effectiveSelection } : {}),
      ...(isNewQuery && draftId !== undefined ? { issuing_draft_id: draftId } : {}),
      // nueva-consulta-en-proyecto-personal — omitted entirely (not sent as
      // `null`) when there is no project to group into, so every pre-existing
      // exact-shape assertion on this call (no bar activated) is untouched.
      ...(effectiveAttachProjectId
        ? { attach_project_id: effectiveAttachProjectId }
        : {}),
    });
  }


  const openMessage =
    history.find(
      (m): m is ChatMessage => !isHiddenItem(m) && m.id === openSources?.messageId
    ) ?? null;
  // The drawer can also be opened from a chip of the answer still streaming.
  const openSourcesList =
    openSources?.messageId === STREAMING_MESSAGE_ID
      ? (streaming?.sources ?? [])
      : (openMessage?.response.sources ?? []);

  // chat-query §el-texto-streameado-se-muestra-y-el-final-lo-reemplaza. While the
  // query is in flight the "Procesando" turn shows what the stream delivered so far,
  // through the SAME renderer as an answered turn (markdown + citations), minus a
  // citation marker still being written at the tail. Until there is visible text the
  // Spinner stays. NOT a live region: announcing every fragment would make a screen
  // reader unusable; the full answer is announced once, when `final` lands it in
  // `history`. The `final` answer REPLACES this text (the turn is re-rendered from
  // `final`, not from the deltas), and an `error` discards it — the hook clears
  // `streaming` when the mutation settles. No thumbs here: the turn has no canonical
  // `message_id` until `final` (support-agent-answer-experience
  // §un-turno-fallido-no-ofrece-pulgares).
  const visibleStreamedText =
    isPending && streaming ? holdBackPartialCitation(streaming.text) : "";
  const inFlightAnswer =
    streaming && visibleStreamedText.trim() !== "" ? (
      <MessageBubble
        answer={visibleStreamedText}
        sources={streaming.sources}
        confidence={null}
        usage={null}
        onOpenSources={(group) => setOpenSources({ messageId: STREAMING_MESSAGE_ID, group })}
        actions={<></>}
      />
    ) : (
      <ProcessingRow />
    );

  // Bounded to its parent (`h-full min-h-0`): the transcript takes the remaining
  // height and scrolls, the composer sits below it and never scrolls away.
  // `relative` on the transcript makes it the containing block of every
  // `sr-only` (`position: absolute`) descendant. Without it such an element
  // escapes the scroll clip and stretches the DOCUMENT to the transcript's full
  // height — measured, 2934px in a 720px window, from the composer's label
  // while the composer still lived inside the scroll region.
  //
  // DEFENSIVE TODAY, NOT OBSERVABLE: the composer is outside the transcript now,
  // and in the e2e's conversation nothing inside it renders an `sr-only`, so
  // removing `relative` leaves `chat-single-scroller.spec.ts` green (mutated
  // against this tree). It starts to matter the day an `sr-only` descendant is
  // added — a message control with a hidden label, say.
  // The scope the next question carries — the SAME values `handleSubmit` sends — so the
  // selector can never show one scope while the query travels with another.
  const scopeControlState: ChatScopeControlState = {
    selection: effectiveSelection,
    readOnly: !isNewQuery,
    entryNames: persistedEntries.map((entry) => ({
      areaId: entry.area_id,
      areaName: entry.area_name,
    })),
    unavailableAreaIds,
    isPending,
    hasConversation: activeConversationId !== null,
    isScopeResolved: !isConversationScopeUnresolved && !isHistoryLoading,
  };

  return (
    <div className="flex h-full min-h-0 flex-col gap-4">
      {renderScopeControl?.(scopeControlState)}
      <div
        ref={transcriptRef}
        data-testid="chat-transcript"
        className="relative flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto"
      >
        {/* Loading phase (history-loading-phase-suppresses-empty-state, figma-conversation-
            domain slice b): the initial server-loaded history fetch is in flight. Shows the
            same Spinner atom as "Procesando" (still at most one role="status" total —
            isPending and isHistoryLoading are mutually exclusive by construction, see
            deriveQueryPhase), suppressing EmptyQueryState so it never flashes before the
            real history (or its absence) is known. */}
        {queryPhase === "loading" && (
          <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
            <Spinner label="Cargando conversación..." />
            <span className="text-xs text-muted-foreground">Cargando…</span>
          </div>
        )}

        {/* Empty phase — EmptyQueryState (Fase 5/WU-6), mounted here (Fase 7/WU-7b) */}
        {queryPhase === "empty" && !isBlocked && <EmptyQueryState onSubmit={handleSubmit} />}

        {/* A `blocked` conversation (D8): the WHOLE transcript is the access notice —
            once, in place of every hidden turn, and never the empty state of a new
            query. An answer asked after it (General re-authorizes) renders below. */}
        {isBlocked && <AccessUnavailableNotice />}

        {/* RESI-001 — the history/scope fetch failed and no history is known yet.
            Deliberately NOT EmptyQueryState: its suggestion chips call `onSubmit`
            directly, which would submit with `effectiveScopeKind` silently
            defaulted to "general" while the conversation's real scope is still
            unknown. This is the ONLY affordance in this phase, and it does not
            submit anything on its own. */}
        {queryPhase === "error" && (
          <div
            role="alert"
            className="flex flex-col gap-2 rounded-lg bg-destructive/10 border border-destructive/30 p-4 text-sm text-destructive"
          >
            <p>No se pudo cargar esta conversación.</p>
            <button
              type="button"
              onClick={() =>
                shouldResumeLatest && activeConversationId === null
                  ? latestConversationQuery.refetch()
                  : turnsQuery.refetch()
              }
              className="self-start rounded-md border border-destructive/40 px-3 py-1.5 text-sm font-medium hover:bg-destructive/10 focus:outline-none focus:ring-2 focus:ring-ring"
            >
              Reintentar
            </button>
          </div>
        )}

        {/* Message history */}
        {history.map((msg) => {
          // A hidden turn keeps its place and shows ONLY the notice: no question,
          // answer, citations, feedback or retry (chat-query
          // §el-chat-muestra-los-avisos-de-acceso). In a blocked conversation the
          // single notice above already stands for all of them.
          if (isHiddenItem(msg)) {
            return isBlocked ? null : <AccessUnavailableNotice key={msg.id} />;
          }
          const sources = msg.response.sources;
          const confidence = msg.response.retrieval_agreement ?? msg.response.confidence;

          // null-answer-turn-renders-retry-affordance: the RAG pipeline failed to
          // generate a response for this turn (distinct from the "no context found"
          // case, which has a non-null answer and confidence=0.0). Render the question
          // and a retry affordance instead of MessageBubble — NOT an error toast, this
          // is a per-turn data state, not an HTTP error.
          if (msg.response.answer === null) {
            return (
              <TranscriptTurn key={msg.id} question={msg.question} scrollerRef={transcriptRef}>
                <div className="flex flex-col gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
                  <p className="text-sm text-muted-foreground">
                    No se pudo generar una respuesta para esta pregunta.
                  </p>
                  <button
                    type="button"
                    onClick={() => handleSubmit(msg.question)}
                    className="self-start rounded-md border border-input px-3 py-1.5 text-sm font-medium text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring"
                  >
                    Reintentar
                  </button>
                </div>
              </TranscriptTurn>
            );
          }

          const shownFeedback = answerFeedback.displayed(msg.id, msg.feedback);
          return (
            // The user question (pinned at the top while this turn is read),
            // then the assistant answer.
            <TranscriptTurn key={msg.id} question={msg.question} scrollerRef={transcriptRef}>
              <MessageBubble
                answer={msg.response.answer}
                sources={sources}
                confidence={confidence}
                usage={msg.response.usage}
                onOpenSources={(group) => setOpenSources({ messageId: msg.id, group })}
                onDownloadSource={handleDownloadSource}
                actions={
                  <AnswerFeedbackControls
                    confidence={confidence}
                    usage={msg.response.usage ?? null}
                    value={shownFeedback?.value ?? null}
                    comment={shownFeedback?.comment ?? null}
                    onVote={(value) => answerFeedback.vote({ messageId: msg.id, value })}
                    onComment={(comment) =>
                      answerFeedback.vote({ messageId: msg.id, value: "down", comment })
                    }
                    disabled={answerFeedback.isVoting(msg.id)}
                    // Integration risk this phase makes real (see file header): an
                    // EARLIER message's confirmation must not coexist with the
                    // transcript's processing Spinner below — both are role="status".
                    suppressConfirmation={queryPhase === "processing"}
                  />
                }
              />
              {msg.scopeNotice && <ScopeDegradedNotice notice={msg.scopeNotice} />}
            </TranscriptTurn>
          );
        })}

        {/* "Procesando" row — gated on the phase ALONE (not on pendingQuestion), so
            test_spinner_visible_when_is_pending_true (which never submits, so
            pendingQuestion === null) still finds exactly one role="status". The pending
            question echo is a separate condition on pendingQuestion, nested inside. */}
        {queryPhase === "processing" &&
          (pendingQuestion ? (
            // The in-flight question pins like any answered turn's.
            <TranscriptTurn question={pendingQuestion} scrollerRef={transcriptRef}>
              {inFlightAnswer}
            </TranscriptTurn>
          ) : (
            <div className="flex flex-col gap-2">{inFlightAnswer}</div>
          ))}

        {/* Error toast */}
        {/* P4: the follow-up was rejected because no part of the persisted selection
            is available any more — its own message, not the server detail. */}
        {error && !isPending && isScopeRevoked(error) && <NoAvailableScopeMessage asAlert />}

        {/* A document download that failed (voseo; the same 404 for every denial). */}
        {downloadError && (
          <div
            role="alert"
            className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive"
          >
            {downloadError}
          </div>
        )}

        {/* A vote that could not be saved: read IN RENDER from the feedback mutation,
            so a panel that unmounted before the PUT failed shows nothing. */}
        {answerFeedback.error && (
          <div
            role="alert"
            className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive"
          >
            No se pudo guardar tu voto. Intentá de nuevo.
          </div>
        )}

        {error && !isPending && !is401(error) && !isScopeRevoked(error) && !isAbortError(error) && (
          <div
            role="alert"
            className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive"
          >
            {resolveErrorMessage(error)}
          </div>
        )}
      </div>

      {/* Input + send. figma-conversation-chrome, slice a, unit 1: the inline
          "new chat" action that used to render here is gone — its replacement is the
          sidebar's "+ Nueva consulta" (chat-composer-drops-new-chat-button).

          Bugfix (dev smoke test) + product decision: keyed by the `conversationId`
          PROP (as a string, so `undefined` and `null` are distinct keys, unlike a
          raw `key={conversationId}` where both collapse to "no key") — remounting
          this ONE leaf clears its own uncontrolled input state exactly when the
          prop changes, discarding an unsent draft on "Nueva consulta" (same
          behavior as Claude Code). Scoped to this leaf, not a `key` on the whole
          `ChatPanel`: the rest of this component's state (history and the sources
          drawer; votes are persisted per turn, not held here) must NOT be thrown
          away by every intent change, and
          `activeConversationId` changing internally from a mutation response must
          NOT remount this either — only the PROP identity does. */}
      <div className="flex shrink-0 flex-col gap-2">
        {hasNoAvailableEntry && <NoAvailableScopeMessage />}
        <ChatComposer
          key={String(conversationId)}
          isPending={isPending}
          // general-query-scope §el-scope-de-conversacion-es-un-valor-persistido:
          // while `isHistoryLoading` is true the conversation's own scope is not
          // known yet (see `resolvedConversationRow` above), and a submit issued
          // in that window would fall back to General with no signal. Disabling
          // the composer for the same window `isHistoryLoading` already gates
          // (the "Procesando"/empty-state phase) closes the gap instead of
          // narrowing it.
          //
          // RESI-001: `queryPhase === "error"` closes the SAME gap for a fetch
          // that FAILED instead of merely being slow, with NO history resolved
          // yet — a failed fetch with nothing loaded never resolves
          // `resolvedConversationRow` either, so the scope stays exactly as
          // unknown as it was while loading. Reusing `queryPhase` here (rather
          // than a second `isHistoryError` check) means a REFETCH failing
          // AFTER an earlier successful load — which `deriveQueryPhase` already
          // keeps in "answered", not "error" — does not needlessly re-disable
          // an already-usable composer; see
          // `test_answered_conversation_survives_a_later_refetch_error_without_hiding_history`.
          // `isConversationScopeUnresolved` is the same condition `handleSubmit`
          // enforces, surfaced in the UI: the guard there makes a submit
          // impossible, and this makes it VISIBLY impossible rather than a click
          // that silently does nothing.
          disabled={
            isHistoryLoading ||
            queryPhase === "error" ||
            isConversationScopeUnresolved ||
            hasNoAvailableEntry ||
            (isNewQuery && !isSelectionSendable(effectiveSelection))
          }
          onSubmit={handleSubmit}
        />
      </div>

      {/* ONE drawer for every message (design.md Decisión 4) — cero fetch, reads
          whichever message's sources are already in `history`. */}
      <SourcesDrawer
        sources={openSourcesList}
        open={openSources !== null}
        focusGroup={openSources?.group}
        onOpenChange={(open) => {
          if (!open) setOpenSources(null);
        }}
      />
    </div>
  );
}
