// mock-backend.ts — Playwright route interceptors for the backend API.
//
// Used by E2E tests to avoid running the real backend.
// Intercepts POST /query, POST /collections/{id}/sources, the conversation GET
// routes, and the conversation PATCH (rename) route with fixed responses matching
// the frozen backend contract (QueryResponse, CreateSourceResponse,
// ListConversationsResponse, ConversationDetail).
//
// Spec: MOCK BACKEND — intercept the API calls with page.route
// Frozen contract: query.py (QueryResponse), sources.py (CreateSourceResponse)
// Req: e2e-mock-backend-stubs-conversation-routes

import { Page } from "@playwright/test";

export interface QueryMockOptions {
  answer?: string;
  sources?: Array<{ source_url: string; chunk_index: number }>;
  confidence?: number | null;
  status?: string;
  conversation_id?: string;
  message_id?: string;
}

export interface SourceMockOptions {
  source_id?: string;
  job_id?: string;
  status?: string;
}

// mockQueryEndpoint — intercepts POST requests to the /query endpoint.
//
// Default response matches the analyst-flow scenario from the spec:
//   answer: "Un acorde es la combinacion de tres o mas notas"
//   sources: [{ source_url: "s3://mobeats-kb/teoria-musical.pdf", chunk_index: 2 }]
//   confidence: 0.82
export async function mockQueryEndpoint(
  page: Page,
  options: QueryMockOptions = {}
): Promise<void> {
  const {
    answer = "Un acorde es la combinacion de tres o mas notas",
    sources = [{ source_url: "s3://mobeats-kb/teoria-musical.pdf", chunk_index: 2 }],
    confidence = 0.82,
    status = "ok",
    conversation_id = "conv-mock-001",
    message_id = "msg-mock-001",
  } = options;

  await page.route("**/query", async (route, request) => {
    if (request.method() === "POST") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          answer,
          sources,
          confidence,
          status,
          conversation_id,
          message_id,
        }),
      });
    } else {
      await route.continue();
    }
  });
}

// mockSourcesEndpoint — intercepts POST requests to the sources endpoint.
// Route pattern: **/collections/*/sources (renamed from **/projects/*/sources
// by adr-040-rename-restante — playwright-msw-stub-glob-no-sobre-ancho: scoped
// to the real collection resource, never a bare "**/collections/*/" that would
// also swallow the detail route).
export async function mockSourcesEndpoint(
  page: Page,
  options: SourceMockOptions = {}
): Promise<void> {
  const {
    source_id = "src-mock-001",
    job_id = "job-mock-001",
    status = "queued",
  } = options;

  await page.route("**/collections/*/sources", async (route, request) => {
    if (request.method() === "POST") {
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({ source_id, job_id, status }),
      });
    } else {
      await route.continue();
    }
  });
}

export interface ConversationMockOptions {
  conversationId?: string;
  title?: string;
  conversations?: Array<{
    id: string;
    title: string;
    updated_at: string;
    message_count: number;
    project_id?: string | null;
    scope_kind?: "general" | "area";
    area_id?: string | null;
    area_name?: string | null;
  }>;
  turns?: Array<{
    id: string;
    turn_index: number;
    question: string;
    answer: string | null;
    confidence: number | null;
    retrieval_agreement: number | null;
    sources: Array<{ source_url: string; chunk_index: number }>;
    usage: unknown;
    created_at: string;
  }>;
}

// mockConversationEndpoints — intercepts the conversation routes
// ChatPanel/ConversationTitleClient/AppSidebarClient depend on
// (figma-conversation-domain slice b; figma-conversation-chrome slice a, unit 12):
//   GET   /conversations         (useConversations, person history)
//   GET   /conversations?limit=1 (useLatestConversation, resume-latest)
//   GET   /conversations/{cid}   (useConversationTurns, history load)
//   PATCH /conversations/{cid}   (useRenameConversation, inline rename)
//
// A3: ALL FOUR ARE UNNESTED NOW, and stubbing them is not optional bookkeeping.
// If the mock stops intercepting one, the /chat E2E specs hit a backend that does
// not exist and the sidebar — or the rename — fails for a reason that has nothing
// to do with the product (e2e-mock-backend-stubs-conversation-routes).
//
// THE TWO PATTERNS NOW SHARE A PREFIX, WHICH THEY DID NOT WHILE THE DETAIL LIVED
// UNDER "/collections/*/" (renamed from "/projects/*/"). "**/conversations*" and
// "**/conversations/*" overlap, and
// a glob that is too wide makes the DETAIL stub answer the LIST request with the
// wrong shape — the E2E then fails with a render error instead of a routing one.
// Playwright matches the LAST-registered handler first, so the more specific
// detail pattern is registered LAST; and the handler itself decides list-vs-detail
// by reading the path rather than by trusting which pattern matched.
//
// Fixture shapes match ListConversationsResponse / ConversationDetail (types/api.ts).
// The nested routes A3 retires are deliberately NOT stubbed: a spec still calling
// one MUST fail loudly rather than be served a fixture for a URL that no longer
// exists in production.
export async function mockConversationEndpoints(
  page: Page,
  options: ConversationMockOptions = {}
): Promise<void> {
  const {
    conversationId = "conv-mock-001",
    title = "Conversación mock",
    conversations = [
      {
        id: conversationId,
        title,
        updated_at: new Date().toISOString(),
        message_count: 0,
        project_id: null,
        scope_kind: "general",
        area_id: null,
        area_name: null,
      },
    ],
    turns = [],
  } = options;

  // Shared handler for the conversation GET/PATCH routes — dispatches on the URL's
  // pathname (list vs detail) and the HTTP method, rather than relying on
  // Playwright's glob dialect for the distinction between a query string and a
  // `/{id}` path segment.
  const handleConversationsRequest: Parameters<Page["route"]>[1] = async (
    route,
    request
  ) => {
    const method = request.method();
    const url = new URL(request.url());
    // Path after "/conversations": "" (list) or "/{conversationId}" (detail).
    const afterConversations = url.pathname.split("/conversations")[1] ?? "";
    const isDetail = afterConversations.replace(/^\/+/, "").length > 0;

    // PATCH always targets the detail route (there is no bare-list PATCH) — echo the
    // edited title back in a fixed conversation payload, per
    // e2e-mock-backend-stubs-conversation-routes.
    if (method === "PATCH" && isDetail) {
      const body = request.postDataJSON() as { title?: string } | null;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: conversationId,
          title: body?.title ?? title,
          updated_at: new Date().toISOString(),
          message_count: turns.length,
        }),
      });
      return;
    }

    if (method !== "GET") {
      await route.continue();
      return;
    }

    if (isDetail) {
      // scope_kind/area_id mirror the matching row in `conversations` when one
      // exists (same id), defaulting to General — matches the real contract
      // widened for general-query-scope §el-scope-de-conversacion-es-un-valor-persistido.
      const ownRow = conversations.find((c) => c.id === conversationId);
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: conversationId,
          title,
          updated_at: new Date().toISOString(),
          scope_kind: ownRow?.scope_kind ?? "general",
          area_id: ownRow?.area_id ?? null,
          turns,
        }),
      });
    } else {
      // Honors `limit` the way the endpoint does: the resume-latest request is
      // `?limit=1`, and a stub that returned the whole list for it would make a
      // client reading `conversations[0]` look correct against a server that
      // returns exactly one row.
      const limitParam = url.searchParams.get("limit");
      const limit = limitParam === null ? conversations.length : Number(limitParam);
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ conversations: conversations.slice(0, limit) }),
      });
    }
  };

  // Person-scoped LIST route: "*" excludes "/", so this pattern covers
  // "/conversations" and "/conversations?limit=1" and stops at the slash before a
  // conversation id. Registered FIRST so the more specific detail pattern below
  // wins where they overlap — Playwright matches the last-registered handler
  // first.
  await page.route("**/conversations*", handleConversationsRequest);
  // DETAIL and PATCH: one more required path segment (the conversation id).
  // Registered LAST on purpose (see the header): with the routes unnested the two
  // patterns share a prefix, and the order is what keeps the list request from
  // being answered with a detail payload.
  await page.route("**/conversations/*", handleConversationsRequest);
}
