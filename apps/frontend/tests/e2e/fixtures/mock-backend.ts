// mock-backend.ts — Playwright route interceptors for the backend API.
//
// Used by E2E tests to avoid running the real backend.
// Intercepts POST /query, POST /collections/{id}/sources, the conversation GET
// routes, the conversation PATCH (rename) route, and GET /me with fixed
// responses matching the frozen backend contract (QueryResponse,
// CreateSourceResponse, ListConversationsResponse, ConversationDetail,
// MeResponse).
//
// consulta-multi-area-coleccion: the shapes are TYPED against `types/api.ts` (they
// used to be untyped literals, which is how this file kept the retired single-area
// `scope_kind`/`area_id` shape after the client moved on). `POST /query` answers with
// `scope_notice`; the list rows carry `scope_kind` + `scope_entries` + `access_state`;
// the detail carries `access_state` and `scope.entries[].available`; every turn
// carries `hidden`. Sensitivities are the DDL literals.
//
// Spec: MOCK BACKEND — intercept the API calls with page.route
// Frozen contract: query.py (QueryResponse), sources.py (CreateSourceResponse)
// Req: e2e-mock-backend-stubs-conversation-routes

import { Page } from "@playwright/test";
import type {
  CollectionInfo,
  Conversation,
  ConversationDetail,
  ConversationDetailScope,
  ConversationTurn,
  AccessState,
  MeResponse,
  QueryResponse,
  ScopeNotice,
  TurnFeedback,
} from "@/types/api";

export interface QueryMockOptions {
  answer?: string;
  sources?: Array<{ source_url: string; chunk_index: number; text?: string }>;
  confidence?: number | null;
  status?: string;
  conversation_id?: string;
  message_id?: string;
  scope_notice?: ScopeNotice | null;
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
//   sources: [{ source_url: "s3://mobeats-kb/teoria-musical.pdf", chunk_index: 2,
//               text: "Un acorde mayor se forma con la tonica, la tercera mayor y la quinta justa" }]
//   confidence: 0.82
// `text` is the fragment the model saw (fragmentos-en-panel-de-fuentes); the real
// backend sends it on every new turn.
export async function mockQueryEndpoint(
  page: Page,
  options: QueryMockOptions = {}
): Promise<{ streamBodies: string[] }> {
  const {
    answer = "Un acorde es la combinacion de tres o mas notas",
    sources = [
      {
        source_url: "s3://mobeats-kb/teoria-musical.pdf",
        chunk_index: 2,
        text: "Un acorde mayor se forma con la tonica, la tercera mayor y la quinta justa",
      },
    ],
    confidence = 0.82,
    status = "ok",
    conversation_id = "conv-mock-001",
    message_id = "msg-mock-001",
    scope_notice = null,
  } = options;

  const response: QueryResponse = {
    answer,
    sources,
    confidence,
    status,
    usage: null,
    conversation_id,
    message_id,
    scope_notice,
  };

  await page.route("**/query", async (route, request) => {
    if (request.method() === "POST") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(response),
      });
    } else {
      await route.continue();
    }
  });

  // streaming-e-hilo-de-conversacion: the browser asks through POST /query/stream by
  // default. The stub answers the SAME `QueryResponse` as the `final` event of a
  // complete SSE body (chat-query §e2e-mock-backend-stubs-conversation-routes). The
  // body is delivered WHOLE, so no E2E proves incremental rendering — declared limit,
  // covered by vitest (ChatPanel.streaming.test.tsx).
  //
  // `streamBodies` records every body served, in order. Specs read the stream from here,
  // NOT from `response.text()`: the client consumes the SSE body through a
  // ReadableStream and Chromium may already have released it ("Network.getResponseBody:
  // No data found for resource"), which failed analyst-flow in CI on every retry.
  const streamBodies: string[] = [];
  await page.route("**/query/stream", async (route, request) => {
    if (request.method() === "POST") {
      const body = queryStreamBody(response);
      streamBodies.push(body);
      await route.fulfill({
        status: 200,
        contentType: "text/event-stream; charset=utf-8",
        body,
      });
    } else {
      await route.continue();
    }
  });
  return { streamBodies };
}

/**
 * A complete `POST /query/stream` body for `response`, with the server's grammar
 * (`meta sources delta+ final`, plus a heartbeat comment) and `final` equal to the JSON.
 */
export function queryStreamBody(response: QueryResponse): string {
  let id = 0;
  const frame = (event: string, data: unknown) => {
    id += 1;
    return `id: ${id}\nevent: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
  };
  const answer = response.answer ?? "";
  const half = Math.ceil(answer.length / 2);
  return [
    frame("meta", {
      protocol: 1,
      conversation_id: response.conversation_id,
      conversation_created: true,
      scope_notice: response.scope_notice,
      heartbeat_interval_s: 15.0,
    }),
    frame("sources", { sources: response.sources }),
    ": ping\n\n",
    frame("delta", { text: answer.slice(0, half) }),
    frame("delta", { text: answer.slice(half) }),
    frame("final", response),
  ].join("");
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
  /** The list rows (`GET /conversations`), exactly as the contract types them. */
  conversations?: Conversation[];
  /** The detail's turns; a `hidden: true` turn carries no content (D8). */
  turns?: ConversationTurn[];
  /**
   * The detail's `access_state`. Defaults to the matching list row's, then `"ok"`.
   */
  accessState?: AccessState;
  /**
   * The detail's `scope`. Defaults to the matching list row's entries, each
   * `available: true`.
   */
  detailScope?: ConversationDetailScope;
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
        scope_entries: [],
        access_state: "ok",
      },
    ],
    turns = [],
    accessState,
    detailScope,
  } = options;

  /** The last vote the feedback stub received, per message id (`null` = cleared). */
  const votes = new Map<string, TurnFeedback | null>();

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
    // e2e-mock-backend-stubs-conversation-routes. The backend answers with the full
    // list-row shape (ConversationSummaryOut: 8 fields), so the mock echoes the same
    // row with only the title and updated_at changed.
    if (method === "PATCH" && isDetail) {
      const body = request.postDataJSON() as { title?: string } | null;
      const row =
        conversations.find((c) => c.id === conversationId) ?? conversations[0];
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...row,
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
      // The scope and access state mirror the matching row in `conversations` when
      // one exists (same id), defaulting to General / "ok" — the detail contract of
      // conversation-endpoints §detalle-de-conversacion-con-turnos-acotados-por-limit.
      const ownRow = conversations.find((c) => c.id === conversationId);
      const detail: ConversationDetail = {
        id: conversationId,
        title,
        updated_at: new Date().toISOString(),
        access_state: accessState ?? ownRow?.access_state ?? "ok",
        scope: detailScope ?? {
          kind: ownRow?.scope_kind ?? "general",
          entries: (ownRow?.scope_entries ?? []).map((entry) => ({ ...entry, available: true })),
        },
        turns: turns.map((turn) =>
          turn.hidden || !votes.has(turn.id) ? turn : { ...turn, feedback: votes.get(turn.id) ?? null }
        ),
      };
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(detail),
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

  // PUT /conversations/{cid}/messages/{mid}/feedback (answer-feedback). The stub
  // keeps the last vote per message, exactly as the endpoint persists it, and the
  // detail above reads it back — so "the vote survives a reload" can pass. Its pattern
  // has two more segments than "**/conversations/*", and Playwright's "*" never
  // crosses a "/", so neither conversation stub can answer it (or vice versa).
  await page.route("**/conversations/*/messages/*/feedback", async (route, request) => {
    if (request.method() !== "PUT") {
      await route.continue();
      return;
    }
    const messageId = new URL(request.url()).pathname.split("/messages/")[1].split("/")[0];
    const body = request.postDataJSON() as { value: "up" | "down" | null; comment?: string | null };
    const comment = body.value === "down" ? (body.comment ?? null) : null;
    votes.set(messageId, body.value === null ? null : { value: body.value, comment });
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ message_id: messageId, value: body.value, comment }),
    });
  });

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

// ---------------------------------------------------------------------------
// mockMeEndpoint — GET /me (identity-authz-and-areas, PR2b)
// ---------------------------------------------------------------------------

/**
 * Mirrors the `Role` union in `helpers/auth.ts` (NOT imported from there — this
 * file and `auth.ts` would otherwise import each other, and this local copy is
 * cheaper than untangling that for a five-value string union that only changes
 * with the backend's own role enum).
 */
export type MockRole = "org_admin" | "project_manager" | "analyst" | "qa" | "viewer";

/**
 * Per-role `GET /me` fixtures — the missing half of `loginAs`'s mock JWT.
 *
 * `authStore.setSession` (see that file's header) validates ONLY `sub`/`jti`/`exp`
 * from the token, then reaches 'authed' ONLY when BOTH hold:
 *   - `status === "active"`, AND
 *   - `is_admin === true` OR `area_access` is a non-empty array.
 * Every payload below satisfies both, or the whole E2E suite would redirect to
 * `/login` regardless of the token — which is exactly the defect this fixture
 * closes (`helpers/auth.ts`'s docblock used to track it as an open risk).
 *
 * `org_id: "org-test"` on every role matches the JWT's own `orgId` default
 * (`buildMockJwt`) — `authStore` now sources `claims.org_id` from THIS payload,
 * never the token, so the two must agree for a caller that still checks it
 * (`token-storage.spec.ts`'s `login_programatico_configura_claims_por_rol`
 * checks `claims.org_id`, not the token's).
 *
 * `org_admin`: the Admin subject — `is_admin: true`, no Area/Nivel by
 * definition (design D5, see `authStore.ts`'s comment on the two disjuncts).
 * The rest are Area+Nivel subjects with one non-empty `area_access` entry each
 * (`is_own_area: true`, matching their own `level`), differing only in the
 * level number / alias / named permissions a role of that shape would plausibly
 * carry — no test today asserts on `project_manager`/`qa`'s exact fields, so
 * these two are representative fixtures, not derived from a spec assertion.
 */
const ME_RESPONSES: Record<MockRole, MeResponse> = {
  org_admin: {
    org_id: "org-test",
    status: "active",
    email: "admin@mobeats.test",
    display_name: "Admin Organización",
    is_admin: true,
    level: null,
    area_access: [],
    platform_permissions: [],
    admin_permissions: ["gestionar_usuarios", "gestionar_areas", "gestionar_niveles"],
  },
  project_manager: {
    org_id: "org-test",
    status: "active",
    email: "project-manager@mobeats.test",
    display_name: "Gerente de Proyecto",
    is_admin: false,
    level: {
      area_id: "area-1",
      area_name: "Teoría Musical",
      level_number: 3,
      alias: "Gerente",
    },
    area_access: [
      {
        area_id: "area-1",
        area_name: "Teoría Musical",
        sensitivities: ["publico_interno", "restringido", "confidencial"],
        is_own_area: true,
      },
    ],
    platform_permissions: ["gestionar_fuentes_propias", "ver_reportes"],
    admin_permissions: [],
  },
  analyst: {
    org_id: "org-test",
    status: "active",
    email: "analyst@mobeats.test",
    display_name: "Ana Analista",
    is_admin: false,
    level: {
      area_id: "area-1",
      area_name: "Teoría Musical",
      level_number: 2,
      alias: null,
    },
    area_access: [
      {
        area_id: "area-1",
        area_name: "Teoría Musical",
        sensitivities: ["publico_interno", "restringido"],
        is_own_area: true,
      },
    ],
    platform_permissions: ["gestionar_fuentes_propias"],
    admin_permissions: [],
  },
  qa: {
    org_id: "org-test",
    status: "active",
    email: "qa@mobeats.test",
    display_name: "QA Aseguramiento",
    is_admin: false,
    level: {
      area_id: "area-2",
      area_name: "Aseguramiento de Calidad",
      level_number: 1,
      alias: null,
    },
    area_access: [
      {
        area_id: "area-2",
        area_name: "Aseguramiento de Calidad",
        sensitivities: ["publico_interno"],
        is_own_area: true,
      },
    ],
    platform_permissions: [],
    admin_permissions: [],
  },
  viewer: {
    org_id: "org-test",
    status: "active",
    email: "viewer@mobeats.test",
    display_name: "Vera Viewer",
    is_admin: false,
    level: {
      area_id: "area-1",
      area_name: "Teoría Musical",
      level_number: 1,
      alias: null,
    },
    area_access: [
      {
        area_id: "area-1",
        area_name: "Teoría Musical",
        sensitivities: ["publico_interno"],
        is_own_area: true,
      },
    ],
    // Viewer is READ-only: no gestionar_fuentes_propias. Since
    // admin-acceso-completo-y-shell that key no longer gates source creation —
    // the Admin SUBJECT does (`org_admin` above) — and `/sources` is the Admin's
    // only: `viewer_en_sources_ve_acceso_denegado_sin_alta` (viewer-flow.spec.ts)
    // asserts the viewer sees the access-denied notice there.
    platform_permissions: [],
    admin_permissions: [],
  },
};

/**
 * mockMeEndpoint — intercepts GET /me and answers with the fixture for `role`.
 *
 * `overrides` lets a test narrow a single field (e.g. `status: "inactive"` for a
 * no-access scenario) without redefining the whole payload.
 */
/**
 * mockCollectionsEndpoint — intercepta `GET /collections`.
 *
 * hide-chat-collection-selector: las rutas de chat YA NO llaman `GET /collections` (el
 * `CollectionSelector` se retiro); el stub sigue haciendo falta para `/sources`. El
 * parrafo siguiente es la historia de por que se agrego, cuando el chat si lo consumia.
 *
 * POR QUE HACE FALTA, y por que no se noto antes: `chat/page.tsx` monta el
 * `CollectionSelector` SOLO cuando `collectionIds.length > 1`. Sin este stub la lista
 * viene vacia, el selector nunca se renderiza, y cuatro tests fallan buscando
 * `getByRole("combobox")` con el mensaje "element(s) not found" --- que se lee como
 * "el selector se retiro" y no lo es: el `<select>` existe y esta montado.
 *
 * Es la MISMA clase que `GET /me`: un endpoint que la app empezo a consumir y que el
 * mock nunca stubeo. Los dos quedaron invisibles porque la suite no corria.
 *
 * Devuelve DOS colecciones a proposito: con una sola el selector tampoco aparece, y el
 * test pasaria o fallaria por una razon distinta de la que dice verificar.
 *
 * Y LAS DOS VIENEN CON CARPETA VINCULADA. `has_linked_drive_folder` no es
 * opcional en `CollectionInfo`, y la bitacora ofrece SOLO las vinculadas: con
 * el campo ausente el stub dejaba de representar la respuesta real y el primer
 * test que visitara la bitacora iba a ver 'ninguna coleccion vinculada' y a
 * leerlo como un defecto de producto. El parametro esta tipado como
 * `CollectionInfo[]` para que la proxima deriva del contrato no compile...
 * salvo que se la mire: `tests/e2e` esta EXCLUIDO de `tsconfig.json`, asi que
 * ningun gate del repo typechequea este archivo. Verificado con un tsconfig
 * acotado: el campo faltante da TS2741 en las dos lineas de abajo.
 */
export async function mockCollectionsEndpoint(
  page: Page,
  collections: CollectionInfo[] = [
    { id: "proj-1", name: "Proyecto Uno", has_linked_drive_folder: true },
    { id: "proj-2", name: "Proyecto Dos", has_linked_drive_folder: true },
  ]
): Promise<void> {
  await page.route("**/collections", async (route, request) => {
    if (request.method() === "GET") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(collections),
      });
    } else {
      await route.continue();
    }
  });
}


export async function mockMeEndpoint(
  page: Page,
  role: MockRole,
  overrides: Partial<MeResponse> = {}
): Promise<void> {
  const body: MeResponse = { ...ME_RESPONSES[role], ...overrides };

  await page.route("**/me", async (route, request) => {
    if (request.method() === "GET") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(body),
      });
    } else {
      await route.continue();
    }
  });
}
