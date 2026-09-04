// mock-backend.ts — Playwright route interceptors for the backend API.
//
// Used by E2E tests to avoid running the real backend.
// Intercepts POST /query, POST /projects/{id}/sources, the two conversation GET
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
// Route pattern: **/projects/*/sources
export async function mockSourcesEndpoint(
  page: Page,
  options: SourceMockOptions = {}
): Promise<void> {
  const {
    source_id = "src-mock-001",
    job_id = "job-mock-001",
    status = "queued",
  } = options;

  await page.route("**/projects/*/sources", async (route, request) => {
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
//   GET /conversations                      (useConversations, person history)
//   GET /conversations?limit=1              (useLatestConversation, resume-latest)
//   GET /projects/{id}/conversations/{cid}  (useConversationTurns, history load)
//   PATCH /projects/{id}/conversations/{cid} (useRenameConversation, inline rename)
//
// PR3c: the NON-NESTED listing is the one the product now calls, and stubbing it
// is not optional bookkeeping. If the mock stops intercepting it, the /chat E2E
// specs hit a backend that does not exist and the sidebar renders empty for a
// reason that has nothing to do with the product (e2e-mock-backend-stubs-
// conversation-routes). The nested LIST route stays stubbed too — the same
// handler serves it, so an old URL cannot silently reach the network either.
// Fixture shapes match ListConversationsResponse / ConversationDetail (types/api.ts).
// Registered as ONE handler per route since Playwright matches the LAST-registered
// handler for a given URL pattern first; a route without a query string (the detail
// GET/PATCH) still matches "**/projects/*/conversations/*", so the list route (with a
// `?`) must be distinguishable by pattern, not registration order alone.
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
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: conversationId,
          title,
          updated_at: new Date().toISOString(),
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

  // Person-scoped list route (PR3c, the one the product calls): the NON-NESTED
  // "/conversations", with and without a query string. Registered FIRST so the
  // more specific patterns below win where they overlap — Playwright matches the
  // last-registered handler first.
  await page.route("**/conversations*", handleConversationsRequest);
  // Legacy nested list route: "*" excludes "/", which is exactly right here since
  // the list URL's only suffix is a query string (no more slashes).
  await page.route("**/projects/*/conversations*", handleConversationsRequest);
  // Detail route: one more required path segment (the conversation id) — "*" alone
  // would NOT match past the "/" before it, so this needs its own pattern.
  await page.route(
    "**/projects/*/conversations/*",
    handleConversationsRequest
  );
}
