/**
 * TypeScript types mirroring the FROZEN backend contract.
 *
 * These types are derived from the Pydantic schemas in:
 *   apps/backend/src/mobeats_kb/api/schemas/{query,validate,sources,source_config}.py
 *   apps/backend/src/mobeats_kb/ports/auth_port.py
 *   apps/backend/src/mobeats_kb/domain/value_objects/enums.py
 *
 * IMPORTANT: Do NOT modify these types without a corresponding backend schema change.
 * The backend contract is frozen (B2-B5). Type drift = a bug.
 *
 * Design AD-B6-5: types are maintained manually (not generated from OpenAPI)
 * and verified by a typecheck test (types/api.test-types.ts).
 */

// ---------------------------------------------------------------------------
// POST /query
// ---------------------------------------------------------------------------

/**
 * Request body for POST /query (mirrors QueryRequest Pydantic schema).
 *
 * THE AXIS IS THE SCOPE, NOT A COLLECTION ID (PR3c unidad 3.5)
 * ---------------------------------------------------------------------------
 * `project_id` was REMOVED from the backend schema. It used to be the whole
 * axis — `require()` authorized from it and retrieval filtered by exactly
 * `{project_id}` — and it cannot survive, because a scope is 0..N collections
 * (one area spans its sensitivity folders) and a scalar cannot name that.
 *
 * It is removed here rather than kept-and-ignored: Pydantic drops unknown keys,
 * so a client still sending it gets a valid request that silently resolves to
 * General — a WIDER scope than intended, with nothing saying so. A field that
 * looks like it decides something and does not is worse than an absent one.
 *
 * GENERAL OR A SELECTION OF AREA ENTRIES (consulta-multi-area-coleccion, D2)
 * ---------------------------------------------------------------------------
 * A discriminated union over `scope_kind`, so the illegal shapes are
 * UNREPRESENTABLE rather than merely refused: General with entries, an empty
 * selection, and a follow-up that declares a scope. The legacy
 * `scope_kind: "area"` + `area_id` pair is gone (the server answers it 403).
 *
 * - New conversation (`conversation_id: null`): `scope_kind` is REQUIRED. Absent
 *   still resolves to General server-side, and that is exactly why the client
 *   never omits it: an accidental General and a chosen one must be
 *   distinguishable in the request itself.
 * - Follow-up (`conversation_id` set): NO scope field at all. The server reads
 *   and re-authorizes the persisted one (`query-scope-selection
 *   §la-seleccion-persistida-manda-en-cada-repregunta`); a scope here would be a
 *   field that looks like it decides something and does not.
 *
 * Spec: chat-query §types-api-espeja-contrato-backend-frozen,
 *       frontend-auth §tipos-ts-espejan-contrato-backend-frozen
 */
export type QueryRequest = QueryRequestGeneral | QueryRequestSelection | QueryRequestFollowUp;

interface QueryRequestBase {
  question: string;
  /** Number of source chunks to retrieve. Default 10, bounded 1..100. */
  top_k?: number;
}

/** A new conversation scoped to General — every area the caller can read. */
export interface QueryRequestGeneral extends QueryRequestBase {
  scope_kind: "general";
  entries?: never;
  /** `null`: the first question of a panel session creates the conversation. */
  conversation_id: null;
}

/** A new conversation scoped to an explicit, ordered, non-empty list of area entries. */
export interface QueryRequestSelection extends QueryRequestBase {
  scope_kind: "selection";
  entries: [ScopeEntryIn, ...ScopeEntryIn[]];
  conversation_id: null;
}

/** A follow-up: the server-assigned id of the previous response, and no scope. */
export interface QueryRequestFollowUp extends QueryRequestBase {
  scope_kind?: never;
  entries?: never;
  conversation_id: string;
}

/**
 * One entry of a selection on the wire: an area plus either `null` (the WHOLE
 * area, dynamic — it follows the area's current grants) or a non-empty list of
 * folder sensitivities (explicit and static, P8). The literals are the DDL's
 * (`publico_interno` | `restringido` | `confidencial`) and the type stays
 * `string[]` for the same reason `AreaAccessEntry.sensitivities` does: the
 * catalogue belongs to the backend. Never a collection id (P1, D7).
 */
export interface ScopeEntryIn {
  area_id: string;
  sensitivities: string[] | null;
}

/**
 * What part of a persisted selection was unavailable when a follow-up was asked
 * (D10). `null` on the response when nothing degraded. Counts only: the notice
 * never names a folder the reader lost.
 */
export interface ScopeNotice {
  unavailable_folder_count: number;
  unavailable_area_count: number;
}

/**
 * A single source chunk returned in a QueryResponse.
 * Mirrors the source shape in the backend RAG pipeline output.
 * Name: QuerySource (unified per spec review — replaces any previous SourceChunk name).
 */
export interface QuerySource {
  source_url: string;
  chunk_index: number;
  /**
   * Exact text of the fragment the model received. Optional: turns persisted
   * before `fragmentos-en-panel-de-fuentes` do not carry it (no backfill), and
   * the sources panel shows a fallback copy for them.
   */
  text?: string;
}

/**
 * Generation token usage + estimated USD cost.
 * Mirrors the QueryUsage Pydantic schema. null on QueryResponse when the
 * backend can't report it.
 */
export interface QueryUsage {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_usd: number;
  model: string | null;
}

/** Response body for 200 OK on POST /query (mirrors QueryResponse Pydantic schema). */
export interface QueryResponse {
  answer: string | null;
  sources: QuerySource[];
  status: string;
  /**
   * DEPRECATED (tabular-aggregation-guard D4) — use `retrieval_agreement`.
   * Reranker retrieval-fusion agreement score. 0.0 = no context found;
   * null = not computed OR the query was explicitly declined (aggregate
   * question over a tabular source). Kept for backward compatibility —
   * never removed by this change.
   */
  confidence: number | null;
  /**
   * Retrieval-fusion agreement between the semantic and lexical search
   * results (identical value to `confidence`, correctly named). Additive —
   * may be `undefined` if an older backend has not shipped this field yet;
   * the UI falls back to `confidence` in that case (either side may deploy
   * first, tabular-aggregation-guard D4).
   */
  retrieval_agreement?: number | null;
  /** Generation token usage + estimated USD cost. null when the backend can't report it. */
  usage: QueryUsage | null;
  /**
   * Id of the conversation this turn was persisted under — the id the
   * server assigned (existing conversation reused, or a new one created
   * when the request's `conversation_id` was `null`).
   * figma-conversation-domain, slice b.
   */
  conversation_id: string;
  /** Id of the persisted turn/message. figma-conversation-domain, slice b. */
  message_id: string;
  /**
   * The degradation notice of a follow-up whose persisted selection lost part
   * of its access (D10) — `null` when nothing is missing, and always `null` for
   * General. Not persisted on the turn: it describes access at asking time.
   */
  scope_notice: ScopeNotice | null;
}

// ---------------------------------------------------------------------------
// GET /conversations (optionally ?project_id=), GET /conversations/{id}
// ---------------------------------------------------------------------------

/**
 * One conversation summary returned by `GET /conversations`, optionally
 * filtered by the personal project via `?project_id=` (the nested
 * `GET /projects/{project_id}/conversations` route was RETIRED before this
 * rename, by A3 — it never became `/collections/...`). It is also
 * the body of a successful rename (`PATCH`) — the same projection on both.
 *
 * `project_id` IS THE PERSONAL PROJECT THAT GROUPS THE CONVERSATION, AND IT IS
 * `string | null`, NEVER OPTIONAL
 * ---------------------------------------------------------------------------
 * The backend emits it ALWAYS, with `null` for a conversation that is not
 * grouped (`conversation-endpoints`
 * §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad).
 * Typing it `string | undefined` or optional would make "not grouped"
 * indistinguishable from "the server did not send it", and that is exactly the
 * distinction UC-P3 uses to decide whether to OFFER the remove-from-project
 * action. Same defect family as reading an absent `confidence` as
 * `undefined` and then calling `.toFixed()` on it.
 *
 * It is NOT an area, and it MUST NOT be used to derive one. A personal project
 * is the owner's grouper and can span several areas; the area is an access axis
 * over the content. Deriving an area label from this field would fabricate the
 * datum by another route — explicitly forbidden by `chat-query`
 * §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve.
 *
 * There is deliberately no `collection_id` here: nothing reads it from a list
 * row, and adding it for symmetry would be inert structure.
 *
 * `scope_kind`/`scope_entries` — THE ROW'S OWN ACCESS AXIS, FOR THE PER-ROW
 * LABEL (consulta-multi-area-coleccion, D9 / P7)
 * ---------------------------------------------------------------------------
 * `scope_kind` is the closed `"general" | "selection"` and is REQUIRED: the
 * label rule (`scopeLabel`, `lib/chat/querySelection.ts`) is total over it.
 * `scope_entries` is REQUIRED too, `[]` for General — an absent key would make
 * "this is General" indistinguishable from "the server did not send it", the
 * same reasoning as `project_id` above. Each entry's `area_name` is resolved
 * server-side in the listing statement; the client MUST NOT resolve it from
 * `GET /areas` (Admin-gated) nor derive it from `project_id`.
 *
 * `access_state` is computed server-side over EVERY turn of the conversation.
 * A `"blocked"` row stays listed with its ORIGINAL title; the
 * "(Conversación no disponible)" marker is presentation the client appends
 * (Q3) — it never travels and is never persisted.
 */
export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
  message_count: number;
  project_id: string | null;
  scope_kind: ScopeKind;
  scope_entries: ConversationScopeEntry[];
  access_state: AccessState;
}

/** The persisted scope discriminator of a conversation. */
export type ScopeKind = "general" | "selection";

/**
 * `ok`: no turn hidden; `partial`: some hidden and some visible; `blocked`: at
 * least one turn and none visible (conversation-endpoints
 * §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector).
 */
export type AccessState = "ok" | "partial" | "blocked";

/** One persisted entry of a conversation's selection, in persisted order. */
export interface ConversationScopeEntry {
  area_id: string;
  area_name: string;
  /** `null` = the whole area; otherwise the explicit folders (DDL literals). */
  sensitivities: string[] | null;
}

/**
 * A detail scope entry: the same entry plus `available`, computed on EACH read
 * with the reader's profile (D10). Drives the read-only selector and whether
 * the composer is enabled.
 */
export interface ConversationDetailScopeEntry extends ConversationScopeEntry {
  available: boolean;
}

/** The persisted scope of a conversation, as `GET /conversations/{id}` returns it. */
export interface ConversationDetailScope {
  kind: ScopeKind;
  entries: ConversationDetailScopeEntry[];
}

/**
 * Response body for GET /conversations.
 * Wrapped in an object rather than a bare array, mirroring
 * `ListSourcesResponse` (backend: `ListConversationsResponse`, so a sibling
 * field like a cursor or total can be added without breaking every client).
 */
export interface ListConversationsResponse {
  conversations: Conversation[];
}

/**
 * A single persisted turn in a conversation, returned by
 * GET /conversations/{conversation_id}.
 *
 * `answer` is nullable: `null` means the RAG pipeline failed to generate a
 * response for this turn (not the "no context found" case, which has a
 * non-null answer and `confidence: 0.0`). Both `confidence` and
 * `retrieval_agreement` are always present on a persisted turn (unlike the
 * live QueryResponse, where `retrieval_agreement` may be `undefined` during
 * a partial-deploy window).
 *
 * A DISCRIMINATED UNION ON `hidden` (consulta-multi-area-coleccion, D8): a turn
 * citing a folder the reader can no longer read comes back as a marker in its
 * own place — `id`, `turn_index`, `created_at`, `hidden: true` and every content
 * field `null`, nulled in SQL so it never leaves the database. Typing the marker
 * separately makes a hidden turn WITH content unrepresentable, and forces every
 * renderer to discriminate before reading `question`/`answer`.
 */
export type ConversationTurn = VisibleConversationTurn | HiddenConversationTurn;

/** A vote on an answer (answer-feedback, streaming-e-hilo-de-conversacion). */
export type AnswerFeedbackValue = "up" | "down";

/**
 * The persisted vote of a visible turn (conversation-endpoints
 * §el-turno-visible-expone-su-feedback). `comment` only ever accompanies `down`.
 */
export interface TurnFeedback {
  value: AnswerFeedbackValue;
  comment: string | null;
}

/** Body of `PUT /conversations/{id}/messages/{mid}/feedback`; `value: null` clears. */
export interface AnswerFeedbackRequest {
  value: AnswerFeedbackValue | null;
  comment?: string | null;
}

/** Response of that PUT: the state the server persisted. */
export interface AnswerFeedbackResponse {
  message_id: string;
  value: AnswerFeedbackValue | null;
  comment: string | null;
}

export interface VisibleConversationTurn {
  hidden: false;
  id: string;
  turn_index: number;
  question: string;
  answer: string | null;
  confidence: number | null;
  retrieval_agreement: number | null;
  sources: QuerySource[];
  usage: QueryUsage | null;
  created_at: string;
  /**
   * REQUIRED and nullable, never optional: "no vote" and "the server did not send it"
   * must stay distinguishable — the thumbs' initial state is decided on it.
   */
  feedback: TurnFeedback | null;
}

export interface HiddenConversationTurn {
  hidden: true;
  id: string;
  turn_index: number;
  question: null;
  answer: null;
  confidence: null;
  retrieval_agreement: null;
  sources: null;
  usage: null;
  created_at: string;
  feedback: null;
}

/**
 * Response body for GET /conversations/{conversation_id}.
 *
 * `scope` — THE CONVERSATION'S OWN PERSISTED SCOPE, read from THIS response so a
 * client hitting `/chat/{id}` directly (bookmark, pasted link, refresh) never
 * has to guess it from the listing cache. `scope.entries[].available` is
 * computed on each read (D10). `access_state` is computed over every turn, not
 * the page: a `"blocked"` detail is HTTP 200 with no turn content.
 * (Previously: `scope_kind: "general" | "area"` plus `area_id: string | null`.)
 */
export interface ConversationDetail {
  id: string;
  title: string;
  updated_at: string;
  access_state: AccessState;
  scope: ConversationDetailScope;
  turns: ConversationTurn[];
}

// ---------------------------------------------------------------------------
// POST /validate/test-case
// ---------------------------------------------------------------------------

/** Request body for POST /validate/test-case (mirrors ValidateRequest). */
export interface ValidateRequest {
  /** The collection context for RBAC authorization (renamed from `project_id`
   *  by adr-040-rename-restante, mirrors `api/schemas/validate.py`). */
  collection_id: string;
  /** The test case payload to validate — must be a JSON object. */
  test_case: Record<string, unknown>;
}

/** Response body for 200 OK on POST /validate/test-case (mirrors ValidateResponse). */
export interface ValidateResponse {
  is_valid: boolean | null;
  issues: unknown[];
  status: string;
  suggestions: string[] | null;
  confidence: number | null;
}

// ---------------------------------------------------------------------------
// POST /collections/{collection_id}/sources
// ---------------------------------------------------------------------------

/**
 * SourceType — union literal mirroring the 5 discriminator values from source_config.py.
 * Used by SourceTypeSelector, SourceConfigFields, and SourceConfig discriminated union.
 */
export type SourceType =
  | "google_drive"
  | "openproject"
  | "transcript"
  | "video"
  | "manual";

// SourceConfig discriminated union — mirrors source_config.py

/**
 * GoogleDriveConfig — mirrors `GoogleDriveConfig` in
 * `api/schemas/source_config.py` (drive-shared-drive-sync, task 3.2).
 *
 * `folder_id` identifies the FOLDER and stays required. The three below are the
 * FILE identity the sync engine populates on every source it creates; they are
 * optional here for the same reason they are optional on the backend model — a
 * `google_drive` source created by hand has none of them.
 *
 * `relative_path` here is the COMPLETE stored path, sensitivity segment
 * included, because this type mirrors `sources.config`. The value the LISTING
 * publishes (`SourceSummary.relative_path`) is the trimmed one — two different
 * fields with two different contracts, on purpose.
 */
export interface GoogleDriveConfig {
  type: "google_drive";
  folder_id: string;
  file_id?: string;
  drive_id?: string;
  relative_path?: string;
}

export interface OpenProjectConfig {
  type: "openproject";
  project_identifier: string;
  api_url: string;
}

export interface TranscriptConfig {
  type: "transcript";
  meeting_id: string;
}

export interface VideoConfig {
  type: "video";
  video_url: string;
}

export interface ManualConfig {
  type: "manual";
  filename: string;
  content_type: string;
}

/**
 * Discriminated union of source configuration types.
 * The `type` field is the discriminator (mirrors SourceConfig in source_config.py).
 */
export type SourceConfig =
  | GoogleDriveConfig
  | OpenProjectConfig
  | TranscriptConfig
  | VideoConfig
  | ManualConfig;

/** Request body for POST /collections/{collection_id}/sources (mirrors CreateSourceRequest). */
export interface CreateSourceRequest {
  name: string;
  config: SourceConfig;
}

/**
 * Response body for 201 Created on POST /collections/{collection_id}/sources.
 * Mirrors CreateSourceResponse.
 */
export interface CreateSourceResponse {
  source_id: string;
  job_id: string;
  status: string;
}

// ---------------------------------------------------------------------------
// Auth — Claims (mirrors Claims dataclass in ports/auth_port.py)
// ---------------------------------------------------------------------------

/**
 * Resolved auth state stored in the authStore, populated from TWO sources
 * (identity-authz-and-areas, frontend-auth delta, requirement
 * jwt-decodificado-a-claims):
 * - `sub`, `jti`, `exp` decode straight from the JWT — identity only, never a
 *   permission source.
 * - `email` and `name` are NO LONGER token-sourced. Both resolve from `GET /me`
 *   FIRST (`MeResponse.email` / `MeResponse.display_name`, i.e. the `users` row),
 *   with the JWT claim kept only as the fallback for IdP-token mode and for a new
 *   frontend against an older api — see the two precedence chains in
 *   `stores/authStore.ts`. The session token the backend signs carries neither
 *   claim at all (design D4), so "decodes straight from the JWT" would describe
 *   a source that is empty in the deployed mode.
 * - `org_id` y el eje de autorización (`is_admin`/`platform_permissions`/
 *   `admin_permissions`) se resuelven desde `GET /me` (ver `MeResponse` abajo) —
 *   los custom claims del JWT se ignoran como fuente de permisos (ADR-038).
 *
 * PR2b: `project_ids`/`roles` SALIERON de esta interfaz. `/me` ya no los
 * devuelve, así que dejarlos habría sido un campo que siempre llega vacío — y
 * un `[]` no dice "este campo se retiró", dice "esta persona no es miembro de
 * nada", que es peor que la ausencia.
 */
export interface Claims {
  sub: string;
  org_id: string;
  jti: string;
  exp: number;
  /**
   * PR2b — EL EJE DE AUTORIZACIÓN DEL FRONTEND, resuelto en `GET /me`.
   *
   * Reemplaza a `project_ids: string[]` + `roles: Record<string, string>`, que
   * se retiraron con `role_grants`. No es un renombre: los dos viejos expresaban
   * "en qué colecciones sos miembro y con qué TIER"; estos tres expresan "qué
   * tipo de sujeto sos y qué capacidades nombradas tenés", que es un modelo
   * distinto (sin orden entre permisos, y con los dos ejes disjuntos).
   *
   * `collection_ids` NO está acá, y es deliberado (design D7): el conjunto de
   * colecciones accesibles existe en el backend —es lo que filtra el
   * retrieval— y NO viaja al frontend. Por eso `useCan` no puede decidir sobre
   * una colección concreta.
   *
   * Opcionales para que un frontend nuevo contra una api vieja no rompa la
   * validación de la sesión; `canDo` los trata como vacíos, que es fail-closed.
   */
  is_admin?: boolean;
  platform_permissions?: string[];
  admin_permissions?: string[];
  /**
   * El Nivel del sujeto, para DISPLAY (la etiqueta del menú de usuario).
   *
   * Es la otra mitad de "qué es esta persona": `is_admin` responde por el
   * sujeto Admin, esto por el sujeto Área+Nivel. NO es una fuente de permisos —
   * `canDo` no lo lee— y por eso vive acá y no en un store aparte: sale del
   * MISMO `GET /me` que el resto del sujeto, así que no puede quedar
   * desactualizado respecto de él.
   */
  level?: LevelRef | null;
  /**
   * PR6-C (Home V2): el conjunto de accesos por área, tal como `/me` lo resolvió.
   * Hasta esta unidad `/me`'s `area_access` se leía LOCALMENTE en
   * `authStore.setSession` (para el gate de sesión) y se descartaba — nunca
   * viajaba a `Claims`. `HomeClient`'s "General + una tarjeta por área"
   * (`frontend-home §home-cards-son-general-y-una-por-area`) lo necesita para
   * poder renderizar; opcional por la misma asimetría que `platform_permissions`
   * — un frontend nuevo contra una api vieja no debe romper la sesión.
   */
  area_access?: AreaAccessEntry[];
  /**
   * OIDC ID token claims — present when the IdP includes 'email profile' scope.
   * Optional: must NOT fail validation when absent (required fields: sub, jti, exp).
   */
  email?: string;
  name?: string;
}

// ---------------------------------------------------------------------------
// GET /me — identity-authz-and-areas (design §7 S1: GET /me adelantado a S1)
// ---------------------------------------------------------------------------

/**
 * Response body for GET /me. Mirrors `MeResponse` in
 * `api/routers/identity.py`. Todo se resuelve desde la base, NUNCA desde los
 * custom claims del JWT — ignorados como fuente de permisos (frontend-auth
 * delta, requirement jwt-decodificado-a-claims; ADR-038).
 *
 * PR2b: `project_ids`/`roles` SALIERON del payload junto con `role_grants`
 * (`design.md:271`). Es un cambio de contrato de API, no una omisión.
 * `status` reflects the `users` row's lifecycle
 * (design D6: pending/active/inactive) — `pending` never reaches this
 * response (the backend auto-activates on first successful token use), so in
 * practice this is `"active"` or `"inactive"`.
 */
export interface MeResponse {
  org_id: string;
  status: string;
  /**
   * The caller's own email, from their `users` row — the DISPLAY source for the
   * greeting and the user menu (google-idp-and-backend-session).
   *
   * OPTIONAL here while the backend declares it REQUIRED, and the asymmetry is
   * deliberate: this is a wire type, and during a rolling deploy a new frontend
   * can reach an api that predates the field. Strict on what we emit, tolerant on
   * what we consume. `authStore` therefore checks truthiness, never presence.
   *
   * Why it has to come from here at all: the session token the backend signs
   * carries iss/aud/sub/jti/iat/exp and no `email` (design D4), and its `sub` is
   * `users.id`. With `claims.email` sourced only from the token,
   * `getDisplayName(name, email, sub)` fell through to `sub` and the UI greeted
   * the person with that internal UUID — measured in dev on 2026-08-28.
   */
  email?: string;
  /**
   * The caller's own `display_name`, from their `users` row
   * (self-service-tekiio-provisioning Phase 2).
   *
   * OPTIONAL here while the backend declares it REQUIRED — same asymmetry and
   * same reason as `email` above: this is a wire type, and a rolling deploy can
   * put a new frontend against an api that predates the field. Strict on what
   * we emit, tolerant on what we consume.
   *
   * WIRED. `authStore` reads it FIRST in the display-name precedence chain
   * (`stores/authStore.ts`, `displayName`): the `users` row wins, the token's
   * `name` claim is the fallback for IdP-token mode and for a new frontend
   * against an older api, and `undefined` falls through to the existing
   * email/sub derivation.
   *
   * (This note used to say "NOT YET WIRED ... a separate, later change". The
   * wiring shipped in the same diff; the identical note in `tasks.md` was
   * corrected and this copy was missed.)
   */
  display_name?: string;

  // -------------------------------------------------------------------------
  // areas-niveles-proyectos-mvp1 (PR2a) — el EJE NUEVO de acceso.
  //
  // PR2b: ES EL UNICO EJE. Convivia con `project_ids`/`roles` mientras
  // (`api/routers/identity.py`'s `MeResponse`): `role_grants` era todavia la
  // autoridad de los 13 endpoints con `require()` hasta PR2b. El eje viejo se
  // retira en el mismo commit que migra esos endpoints.
  //
  // TODOS OPCIONALES, por la misma asimetria deliberada que `email` y
  // `display_name`: esto es un tipo de cable y un despliegue rodante puede
  // poner un frontend nuevo contra una api que precede a estos campos.
  // Estrictos en lo que emitimos, tolerantes en lo que consumimos.
  // -------------------------------------------------------------------------

  /**
   * Si el sujeto es Admin. El Admin NO tiene Area ni Nivel: es un sujeto
   * distinto de la misma tabla de grants, y el resolver le concede el permiso
   * minimo aunque no exista ninguna fila (design D5).
   */
  is_admin?: boolean;
  /** El sujeto Area+Nivel. `null` mientras nadie se lo asigno — estado normal. */
  level?: LevelRef | null;
  /**
   * DISPERSO: solo las areas con al menos una sensibilidad concedida. Los
   * `collection_id` NO viajan (D7).
   */
  area_access?: AreaAccessEntry[];
  /** Los permisos de plataforma ya RESUELTOS por el backend. */
  platform_permissions?: string[];
  /** Los permisos de administracion ya RESUELTOS por el backend. */
  admin_permissions?: string[];
}

/**
 * El sujeto Area+Nivel del usuario. Espeja `LevelRefResponse` del backend.
 */
export interface LevelRef {
  area_id: string;
  area_name: string;
  level_number: number;
  alias?: string | null;
}

/**
 * Un area alcanzable con las sensibilidades concretas que el sujeto tiene.
 * Espeja `AreaAccessResponse` del backend.
 *
 * `sensitivities` es `string[]` y no una union de literales A PROPOSITO: el
 * catalogo de sensibilidades es del backend (el CHECK del DDL y el enum de
 * dominio son su fuente), y un espejo local de literales es exactamente la
 * clase de tabla duplicada que el delta de `frontend-auth` retira.
 */
export interface AreaAccessEntry {
  area_id: string;
  area_name: string;
  sensitivities: string[];
  /**
   * PR6-C (Home V2, `frontend-home §home-cards-son-general-y-una-por-area`):
   * `true` en la ÚNICA área que es la del Nivel del sujeto — nunca en un
   * acceso cruzado. Siempre `false` para el Admin (no tiene Nivel). Backend:
   * `AreaAccessResponse.is_own_area` (`api/routers/identity.py`).
   */
  is_own_area: boolean;
}

// ---------------------------------------------------------------------------
// GET /collections/{collection_id}/sources
// ---------------------------------------------------------------------------

/**
 * SourceStatus — union literal mirroring the status column in the sources table.
 * Spec R-GS-07, R-GS-02.
 */
export type SourceStatus =
  | "queued"
  | "processing"
  | "completed"
  | "failed"
  | "pending_transcription";

/**
 * SourceSummary — one source entry returned by GET /collections/{collection_id}/sources.
 * Mirrors the SourceSummary Pydantic model in api/schemas/sources.py.
 * Spec R-GS-07: { name, type (SourceType), status (SourceStatus), chunk_count, id,
 * failure_code } — `failure_code` added by sources-debt-paydown (slice B);
 * `format_label` added as a product addition (dev smoke test, slice below).
 *
 * `id` (web-source-upload-and-delete): the source's unique identifier, required
 * so a specific row can be targeted for deletion. Declared after the original 4
 * fields to mirror the backend's `_LIST_SOURCES_SQL` column order — no longer
 * declared LAST now that `failure_code` follows it (sources-debt-paydown).
 *
 * `failure_code` (sources-debt-paydown, design.md D7): closed-set classification
 * of a `failed` source's raw diagnostic — `parse_failed | persistence_failed |
 * storage_failed | timeout_failed | orphaned | drive_fetch_failed |
 * drive_too_large | no_text_extracted | enqueue_failed | invalid_job_payload |
 * embedding_throttled | unknown | null`. The producer is `failure_code` in
 * `application/services/failure_codes.py`; the consumer is `FAILURE_REASON_COPY`
 * in `SourceList.tsx` — a code added on one side MUST be added on the other.
 * `null`/absent on a non-`failed` source, or on a legacy `failed` row that
 * predates this field (both degrade to generic copy in `failureReasonFor`). The
 * raw server-side diagnostic string is NEVER part of this contract (U1).
 * RETRYABLE (reintentar-fuentes-fallidas): `embedding_throttled | orphaned |
 * persistence_failed | enqueue_failed | storage_failed | timeout_failed` — a
 * `failed` row with one of these offers «Reintentar»
 * (`POST /collections/{collection_id}/sources/{source_id}/retry`); every other
 * code is refused with 409. Backend allowlist `RETRYABLE_FAILURE_CODES` in
 * `failure_codes.py`, mirrored once in `SourceList.tsx`.
 *
 * `format_label` (product addition, requested by the user during the dev
 * smoke test — NOT part of R-GS-07 and NOT in the Figma frame for the
 * sources table, `SourceTableRow.tsx` renders the DEVIATION note): the
 * human-readable label for the source's ingested file format (e.g. "PDF
 * Document"), already LABELLED by the backend via `label_for_content_type`
 * (`api/schemas/formats.py`) — the SAME `_FORMAT_META` table
 * `SupportedFormat.label` above already comes from. `null` when the source
 * has no recorded `content_type` at all (every connector-ingested source —
 * google_drive/openproject/transcript/video — has none; only a `manual`
 * upload's config carries the field). The frontend never re-derives or
 * hardcodes this mapping — see `SourceTableRow.tsx`'s render for how the
 * `null` case gets an explained empty state, never a blank cell.
 */
/**
 * SyncStatus — the CLOSED set of synchronisation states the backend publishes
 * (drive-shared-drive-sync, tasks 0.1 + 3.12). Mirrors `SyncStatus` in
 * `api/schemas/sources.py`, which is where the projection from the internal
 * `drive_file_state.state` happens.
 *
 * MUST NOT be `string`. A `string` does not force the UI to contemplate every
 * case, and contemplating every case is exactly what keeps `removed_in_drive`
 * from being rendered as something else. The enforcement is
 * `Record<SyncStatus, string>` in `lib/syncStatus.ts`: with a union literal,
 * omitting a state is a compile error; with `string` it is a blank cell.
 *
 * Seven values, not five. `not_synced` so a source outside Drive governance
 * reports a member of this same set instead of an ambiguous `null`, and
 * `removed_in_drive` because under the R2 retention policy the raw copy is kept
 * for a 404 AND for a move — so without its own value, "deleted in Drive" would
 * be indistinguishable from "moved between folders".
 */
export type SyncStatus =
  | "not_synced"
  | "pending"
  | "synced"
  | "suspended_by_move"
  | "removed_in_drive"
  | "access_lost"
  | "ingestion_error";

export interface SourceSummary {
  name: string;
  type: SourceType;
  status: SourceStatus;
  chunk_count: number;
  id: string;
  failure_code?: string | null;
  format_label?: string | null;
  /**
   * The source's SYNCHRONISATION state — a different fact from `status`, which
   * is the INGESTION state. The table renders them under two separate headers
   * for that reason. Never `null` from the backend: a source with no Drive row
   * reports `not_synced`.
   *
   * Optional here and not required, matching `failure_code`/`format_label`: the
   * field postdates every fixture and caller in this repo. The closed-set
   * guarantee this task is about comes from the union literal above, not from
   * requiredness — `sync_status: "sincronizada"` fails to compile either way.
   */
  sync_status?: SyncStatus;
  /**
   * The Drive path of this source, ALREADY TRIMMED of its first segment by the
   * backend serializer (design D19). That first segment is the sensitivity
   * folder, and the trim happens server-side precisely so it never travels
   * inside this payload — the client must not re-trim, and must not expect to
   * find it here. `null` for a source with no Drive row or no path.
   */
  relative_path?: string | null;
}

/**
 * ListSourcesResponse — response body for GET /collections/{collection_id}/sources.
 * Mirrors ListSourcesResponse Pydantic model.
 * Spec R-GS-02.
 */
export interface ListSourcesResponse {
  sources: SourceSummary[];
}

// ---------------------------------------------------------------------------
// GET /collections/{collection_id}/sources/formats
// ---------------------------------------------------------------------------

/**
 * SupportedFormat — one entry in the supported-formats list.
 * Mirrors the SupportedFormat Pydantic model in api/schemas/formats.py.
 *
 * This is the ONLY source of truth for the manual-upload content_type
 * selector — never hardcode a MIME list in frontend source (frozen decision 4,
 * spec text-parsers §registry-enumeration-is-the-single-source-of-truth).
 *
 * `max_bytes` (ingest-json-source-type review Unit 2, RESIL-001): this
 * format's OWN effective upload cap — `min(SupportedFormatsResponse.
 * max_bytes, a format-specific cap if one exists)`. Equal to the response-
 * level global `max_bytes` for every format with no stricter cap of its own
 * (e.g. `application/pdf`); STRICTER for `application/json`, whose ingestion-
 * time memory bound is tighter than the transport-level cap.
 */
export interface SupportedFormat {
  content_type: string;
  label: string;
  extensions: string[];
  max_bytes: number;
}

/**
 * SupportedFormatsResponse — response body for
 * GET /collections/{collection_id}/sources/formats.
 * Mirrors SupportedFormatsResponse Pydantic model.
 *
 * `max_bytes` single-sources the GLOBAL upload size cap so the frontend
 * never hardcodes it either. Per-format callers should prefer each entry's
 * OWN `max_bytes` in `formats[]` (see `SupportedFormat`) when one exists.
 */
export interface SupportedFormatsResponse {
  formats: SupportedFormat[];
  max_bytes: number;
}

// ---------------------------------------------------------------------------
// GET /collections
// ---------------------------------------------------------------------------

/** One collection returned by GET /collections. */
export interface CollectionInfo {
  id: string;
  name: string;
  /**
   * True when the collection has a Drive folder linked, i.e. it is syncable.
   *
   * The criterion is THE SYNC ENGINE'S, not one the frontend invents: drive id
   * AND folder id both resolved. A "legacy" link — a folder URL saved without
   * resolved identity — is NOT linked, because there is no folder to list and a
   * screen offering it would show a collection that can never have one event.
   *
   * It is the only Drive datum this endpoint publishes: no drive id, no folder
   * id, nothing about the credential.
   */
  has_linked_drive_folder: boolean;
}

// ---------------------------------------------------------------------------
// RFC 7807 ProblemDetail — error responses from the backend
// ---------------------------------------------------------------------------

/**
 * RFC 7807 application/problem+json error response.
 * All error responses from the backend use this shape (B3.1).
 */
export interface ProblemDetail {
  type: string;
  title: string;
  status: number;
  /** May be null: generic auth/RBAC responses omit detail (backend: str | None). */
  detail: string | null;
  instance?: string | null;
  /** Additional fields specific to the error type. */
  [key: string]: unknown;
}

// ---------------------------------------------------------------------------
// 409 duplicate-name conflict — source-duplicate-detection
// ---------------------------------------------------------------------------

/**
 * DuplicateSourceNameProblem — the 4 extension members carried by the 409
 * `application/problem+json` response for an active duplicate source name
 * within a project (`type: "https://mobeats.io/problems/duplicate-source-name"`).
 * Mirrors `DuplicateSourceNameProblem(ProblemDetail)` in
 * `api/schemas/sources.py` (design.md D3/D4). Reaches the frontend via
 * `ApiError.problem` (`lib/api/client.ts`).
 *
 * `overwrite_available` is `false` for every JSON `create_source` call and
 * for a non-`manual` multipart conflict (design.md D6) — it becomes
 * conditionally `true` only for a `manual`-vs-`manual` multipart conflict,
 * wired in a later slice (D1b). `suggested_name` is `null` when the bounded
 * `" (2)".." (100)"` search (design.md D5) is exhausted.
 */
export interface DuplicateSourceNameProblem extends ProblemDetail {
  existing_source_id: string;
  existing_source_type: SourceType;
  overwrite_available: boolean;
  suggested_name: string | null;
}

// ---------------------------------------------------------------------------
// 409 area-in-use — areas-eliminar-y-ordenar
// ---------------------------------------------------------------------------

/**
 * El motivo cerrado del 409 de `DELETE /areas/{area_id}`
 * (`type: "https://mobeats.io/problems/area-in-use"`). Mirrors `AreaInUseCode`
 * en `application/services/area_deletion.py`: los seis ejes en orden de
 * prioridad más `en_uso`, el fallback de una restricción que ningún eje
 * nombra. Llega en `ApiError.problem.code`; el `detail` del mismo cuerpo es
 * un texto fijo en inglés que la UI no muestra.
 */
export type AreaInUseCode =
  | "usuario_asignado"
  | "subarea_con_usuarios"
  | "carpeta_drive"
  | "documentos"
  | "sincronizacion"
  | "conversaciones"
  | "en_uso";

/**
 * El motivo cerrado del rechazo de `PUT /areas/{area_id}/folders/{sensitivity}/link`
 * (`type: "https://mobeats.io/problems/drive-link-rejected"`). Mirrors
 * `DriveLinkRejectedCode` en `application/services/drive_link_rejection.py`.
 * Los tres primeros llegan con 422 (el link está mal), los dos últimos con 503
 * (no se pudo averiguar). Llega en `ApiError.problem.code`.
 */
export type DriveLinkRejectedCode =
  | "not_parseable"
  | "not_found"
  | "access_denied"
  | "credential_error"
  | "unavailable";

// ---------------------------------------------------------------------------
// Users — GET /users, POST /users, GET /users/directory
// (identity-authz-and-areas, design.md §7 S3/S3b, task 5.9)
//
// Mirrors `api/schemas/users.py` field-by-field. TWO DISTINCT SURFACES, TWO
// DISTINCT PAYLOADS — same split the backend module enforces: the admin
// management listing (`ListUsersResponse`) and the recipient directory
// (`ListUsersDirectoryResponse`) share the same underlying table but expose
// different shapes on purpose. `UserDirectoryEntry` declares ONLY
// id/display_name/email, matching `UserDirectoryItem`'s own "by construction"
// omission of role/status/idp_subject.
// ---------------------------------------------------------------------------

/**
 * El SUJETO de un usuario. Mirrors `UserSubjectOut`.
 *
 * PR3b — REEMPLAZA A `role` Y `grants`, Y NO ES UN RENOMBRE. `RoleGrant` y
 * `UserManagementRow.role`/`.grants` se leían de `role_grants`, tabla que PR2b
 * dropeó junto con el enum `Role`. **Este archivo era la raíz del 422**: el
 * contrato de cable había cambiado y el frontend seguía mandando y leyendo el
 * anterior.
 *
 * Los TRES estados son reales y distinguibles, y el tercero es el que importa:
 *   - `is_admin: true` y los otros siete en `null` — el sujeto Admin.
 *   - `is_admin: false` con `level_id` poblado — un Miembro de área.
 *   - `is_admin: false` y todo en `null` — **sin sujeto asignado todavía**, que
 *     es el estado NORMAL de un alta self-service. NO es un error, y la UI
 *     tiene que poder dibujarlo (ver `lib/users/userSubject.ts`).
 *
 * Un objeto anidado y no ocho campos planos, por la misma razón que
 * `AccessProfile`: los ocho se resuelven juntos, del mismo JOIN, y aplanarlos
 * abre la puerta a que uno quede desactualizado respecto de los otros.
 */
export interface UserSubject {
  is_admin: boolean;
  area_id: string | null;
  area_name: string | null;
  subarea_id: string | null;
  subarea_name: string | null;
  level_id: string | null;
  level_number: number | null;
  level_alias: string | null;
}

/**
 * One row of the `GET /users` admin listing. Mirrors `UserManagementItem` —
 * never `idp_subject` (privacy-barred on every projection in
 * `api/schemas/users.py`), y desde PR2b tampoco `role` ni `grants`.
 *
 * La correspondencia campo a campo con el modelo Pydantic la verifica
 * `tests/unit/lib/usersWireContract.test.ts` contra el archivo REAL del
 * backend. Hace falta porque este archivo se mantiene a mano: un fixture
 * tipado contra estas interfaces no caduca cuando el contrato cambia si las
 * interfaces quedaron rancias con él.
 */
export interface UserManagementRow {
  id: string;
  email: string;
  display_name: string;
  status: string;
  subject: UserSubject;
  /** Estado de la invitación por mail: `null` salvo para un usuario `pending`. */
  invitation: InvitationState | null;
}

/**
 * El código CERRADO de un envío de invitación fallido. Mirrors
 * `InvitationErrorCode` (`ports/invitation_mailer_port.py`).
 */
export type InvitationErrorCode = "timeout" | "rejected" | "throttled" | "unavailable" | "unexpected";

/**
 * Estado de la invitación de un `pending`. Mirrors `InvitationState`
 * (`api/schemas/users.py`). `last_sent_at` es ISO-8601; `last_error` es el
 * código del ÚLTIMO envío si falló (`null` si salió o si nunca se envió).
 */
export interface InvitationState {
  last_sent_at: string | null;
  sends_last_24h: number;
  last_error: InvitationErrorCode | null;
}

export interface ListUsersResponse {
  users: UserManagementRow[];
  /** El flag EFECTIVO de envío: con `false`, "Reenviar invitación" no existe. */
  invitations_enabled: boolean;
}

/**
 * Los `code` cerrados de los rechazos de gestión de usuarios (problem+json).
 * Mirrors `UserManagementErrorCode`
 * (`application/services/user_management_errors.py`). La UI decide la copia
 * por este valor, nunca por el `status` ni por el `detail`
 * (`lib/users/userActionErrors.ts`).
 */
export type UserActionErrorCode =
  | "email_domain_not_allowed"
  | "self_action_forbidden"
  | "user_not_pending"
  | "user_referenced"
  | "last_active_admin"
  | "invitations_disabled"
  | "invitation_cooldown"
  | "invitation_daily_limit";

/**
 * Body for `POST /users`. Mirrors `CreateUserRequest` + `SubjectAssignmentMixin`.
 *
 * PR3b — YA NO ES `{email, role}`, Y NO ES UN RENOMBRE
 * ----------------------------------------------------
 * Es nombre, apellido, email y la disyunción **Administrador / Área+Nivel**:
 *
 * - con `is_admin: true`, el cuerpo MUST NOT traer Área, Sub-área ni Nivel —el
 *   servidor responde 422, no los ignora, así que mandarlos no es inocuo—;
 * - sin la marca, el par `(area_id, level_id)` va **completo o ausente**, y la
 *   Sub-área es opcional pero MUST NOT viajar sola.
 *
 * Los tres ids son `string | null` y NO opcionales: `null` es "sin sujeto" y es
 * un valor significativo, no un campo que se puede omitir. `lib/users/memberSubjectDraft.ts`
 * es el único lugar que traduce el borrador del formulario a esta forma.
 *
 * `display_name` sigue fuera del contrato —el servidor lo deriva, ahora de
 * nombre + apellido en vez del local-part del email— y no hay ningún campo de
 * `status`/`active`: el usuario nace `pending` y se activa en su primer login.
 */
export interface CreateUserRequest {
  first_name: string;
  last_name: string;
  email: string;
  is_admin: boolean;
  area_id: string | null;
  subarea_id: string | null;
  level_id: string | null;
}

/**
 * Response for `POST /users` — the freshly created `pending` row.
 *
 * Lleva el SUJETO con la MISMA forma que una fila de `GET /users`, no los
 * campos planos del request: quien acaba de crear un usuario y quien lista
 * usuarios leen la misma estructura, así que no hay dos formas del mismo hecho
 * que puedan divergir.
 */
export interface CreateUserResponse {
  id: string;
  email: string;
  display_name: string;
  status: string;
  subject: UserSubject;
  invitation: CreateUserInvitation;
}

/** Qué pasó con la invitación del alta. `disabled` = el envío está apagado. */
export type InvitationSendStatus = "sent" | "failed" | "disabled";

/** Mirrors `CreateUserInvitation` (`api/schemas/users.py`). */
export interface CreateUserInvitation {
  status: InvitationSendStatus;
}

/**
 * Response for `POST /users/{user_id}/invitation` (sin cuerpo). Mirrors
 * `ResendInvitationResponse`: `error` está siempre presente, `null` si `sent`.
 */
export interface ResendInvitationResponse {
  status: "sent" | "failed";
  error: InvitationErrorCode | null;
}

/**
 * Body for `PUT /users/{user_id}/deactivation`. Mirrors `DeactivationRequest`:
 * booleano estricto y obligatorio, `extra="forbid"`. La respuesta 200 es una
 * `UserManagementRow`.
 */
export interface DeactivationRequest {
  deactivated: boolean;
}

/**
 * Body for `PUT /users/{user_id}/display-name` (edit-user-display-name). Mirrors
 * `RenameUserRequest`: obligatorio, string, `extra="forbid"`. El servidor recorta
 * los extremos ANTES de medir y exige 1..`DISPLAY_NAME_MAX_LENGTH`. La respuesta
 * 200 es una `UserManagementRow`.
 */
export interface RenameUserRequest {
  display_name: string;
}

/**
 * Tope de `users.display_name`: espejo de `DISPLAY_NAME_MAX_LENGTH` de
 * `apps/backend/src/mobeats_kb/api/schemas/users.py`, el mismo para el nombre
 * derivado de `POST /users` y para `PUT /users/{user_id}/display-name`.
 */
export const DISPLAY_NAME_MAX_LENGTH = 200;

/**
 * Body for `PATCH /users/{user_id}`. Mirrors `AssignUserSubjectRequest` /
 * `SubjectAssignmentMixin` (`api/schemas/users.py`) — SIN `is_admin`, y no es
 * un olvido: el endpoint declara `extra="forbid"`, así que el CHECK
 * `users_subject_shape` rechazaría un cuerpo que trajera el tipo de sujeto en
 * vez de sólo escribirlo. Admin y Miembro son mutuamente excluyentes: cambiar
 * de tipo tiene su propia ruta (`SetAdminRoleRequest`, abajo).
 *
 * El par `(area_id, level_id)` va completo o ausente — el mismo predicado que
 * `CreateUserRequest`, escrito una vez en `lib/users/memberSubjectDraft.ts`
 * (`SubjectPayload`, que esta interfaz espeja campo a campo). Los tres en
 * `null` RETIRA el sujeto: es la rama "o ninguno" del par, y sin ella una
 * asignación equivocada no se revierte por API.
 */
export interface AssignUserSubjectRequest {
  area_id: string | null;
  subarea_id: string | null;
  level_id: string | null;
}

/**
 * Body for `PUT /users/{user_id}/admin` — cambiar el tipo de sujeto. Mirrors
 * `SetAdminRoleRequest` (`api/schemas/users.py`): `is_admin` es un booleano
 * JSON **obligatorio y sin default** (`{}` sería una degradación silenciosa) y
 * el endpoint declara `extra="forbid"`, así que ningún otro campo viaja. La
 * respuesta 200 es una `UserManagementRow`, la misma forma que una fila de
 * `GET /users` (`api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`).
 */
export interface SetAdminRoleRequest {
  is_admin: boolean;
}

/**
 * One row of `GET /users/directory` — the recipient picker (R10). ONLY these
 * three fields, by construction — mirrors `UserDirectoryItem`.
 */
export interface UserDirectoryEntry {
  id: string;
  display_name: string;
  email: string;
}

export interface ListUsersDirectoryResponse {
  users: UserDirectoryEntry[];
}

// ---------------------------------------------------------------------------
// Areas — GET /areas (areas-niveles-proyectos-mvp1, PR3b)
//
// El catalogo ASIGNABLE: las Areas de la organizacion con sus Niveles y sus
// Sub-areas. Mirrors `api/schemas/areas.py` field-by-field.
//
// POR QUE ES UN ENDPOINT Y NO SE DERIVA DE `GET /users`
// -----------------------------------------------------
// Es una trampa de arranque con la firma de funcionar. Las opciones de FILTRO
// se derivan de las filas cargadas y esta bien —solo se puede filtrar lo que se
// cargo—, pero derivar las ASIGNABLES de la misma lista dejaria a la PRIMERA
// persona de un Area sin poder ser creada nunca y a un Area recien creada
// invisible. Las dos derivaciones se ven iguales y solo una es valida.
// ---------------------------------------------------------------------------

/**
 * Un Nivel de un Area. Mirrors `AreaLevelOut`.
 *
 * `id` viaja porque es lo que `users.level_id` persiste. Los Niveles son fijos
 * —3 por Area, creados con el Area— asi que sintetizarlos desde `level_number`
 * PARECE seguro: produciria un id inexistente y un 422 `unknown area or level`.
 * El catalogo devuelve los que HAY.
 */
export interface AreaLevel {
  id: string;
  level_number: number;
  alias: string | null;
}

/** Una Sub-area — informativa y no filtrante. Mirrors `AreaSubareaOut`. */
export interface AreaSubarea {
  id: string;
  name: string;
}

/**
 * Un Area con sus Niveles y sus Sub-areas. Mirrors `AreaOut`.
 *
 * Las dos listas pueden venir VACIAS y ninguna es un caso teorico:
 * `subareas: []` es el estado NORMAL de todo despliegue hoy —la tabla no tiene
 * ningun escritor todavia— y `levels: []` describe un Area creada sin sus
 * Niveles.
 */
export interface Area {
  id: string;
  name: string;
  levels: AreaLevel[];
  subareas: AreaSubarea[];
  /**
   * PR6-A-BE addendum (api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas,
   * "cada Área lleva su estado de conexión de carpetas"). 0-3, cuántas de las 3
   * carpetas fijas tienen `drive_link` no nulo. NUNCA el link ni la sensibilidad
   * de cada carpeta — ese detalle es del endpoint de detalle de Área, que no
   * existe todavía (ver `AreasList.tsx`/`AreaDetail.tsx` para el gap documentado).
   */
  folders_linked_count: number;
}

export interface ListAreasResponse {
  areas: Area[];
}

// ---------------------------------------------------------------------------
// PR6-A-BE — superficie de escritura de Areas/Subareas/carpetas (PR6-A-FE la consume)
// ---------------------------------------------------------------------------

/** Body de `POST /areas` (UC-A1). Mirrors `CreateAreaRequest`. */
export interface CreateAreaRequest {
  name: string;
}

/** Una de las 3 carpetas fijas devueltas por `POST /areas`. Mirrors `AreaFolderOut`. */
export interface AreaFolderOut {
  id: string;
  sensitivity: string;
  drive_link: string | null;
}

/** Response de `POST /areas` — el Area con sus 3 carpetas y 3 Niveles. Mirrors `CreateAreaResponse`. */
export interface CreateAreaResponse {
  id: string;
  name: string;
  folders: AreaFolderOut[];
  levels: AreaLevel[];
}

/** Body de `POST /areas/{area_id}/subareas` (UC-A3). Mirrors `CreateSubareaRequest`. */
export interface CreateSubareaRequest {
  name: string;
}

/** Response de alta/edición de Sub-área. Mirrors `SubareaWriteOut`. */
export interface SubareaWriteResponse {
  id: string;
  area_id: string;
  name: string;
}

/**
 * Body de `PUT /areas/{area_id}/folders/{sensitivity}/link` (UC-A2). Mirrors
 * `PutFolderLinkRequest`. MUST NOT validar accesibilidad de Drive — declarado
 * fuera de alcance (`areas-folders-levels`).
 */
export interface PutFolderLinkRequest {
  drive_link: string;
}

/** Response de `PUT /areas/{area_id}/folders/{sensitivity}/link`. Mirrors `PutFolderLinkResponse`. */
export interface PutFolderLinkResponse {
  id: string;
  area_id: string;
  sensitivity: string;
  drive_link: string;
}

// ---------------------------------------------------------------------------
// A-FE.7 — GET /areas/{area_id} (api-endpoints §get-detalle-de-area)
// ---------------------------------------------------------------------------

/**
 * Una de las 3 carpetas fijas, con su estado REAL de vinculación. Mirrors
 * `AreaDetailFolderOut`.
 *
 * `drive_link` es `string | null` y NUNCA opcional — opcional volvería
 * indistinguible "no está vinculada" de "el servidor no mandó el campo".
 */
export interface AreaDetailFolder {
  id: string;
  sensitivity: string;
  drive_link: string | null;
  linked: boolean;
}

/**
 * Response de `GET /areas/{area_id}` — el detalle que `Area`/`ListAreasResponse`
 * NO llevan a propósito. Mirrors `AreaDetailResponse`.
 */
export interface AreaDetailResponse {
  id: string;
  name: string;
  folders: AreaDetailFolder[];
  subareas: AreaSubarea[];
}

// ---------------------------------------------------------------------------
// PR6-B-BE — Roles y Permisos write surface (PR6-B-FE la consume)
// ---------------------------------------------------------------------------

/** Body de los dos `PUT .../content-access/...` (nivel y admin). Mirrors `ContentAccessRequest`. */
export interface ContentAccessRequest {
  granted: boolean;
}

/** Response de los dos `PUT .../content-access/...`. Mirrors `ContentAccessResponse`. */
export interface ContentAccessResponse {
  area_id: string;
  sensitivity: string;
  granted: boolean;
}

/**
 * Las 3 sensibilidades fijas de un Área, como booleanos independientes — SIN
 * jerarquía (§3): `restringido: true` NO implica `publico_interno: true`.
 * Mirrors `SensitivityAccessState`.
 */
export interface SensitivityAccessState {
  publico_interno: boolean;
  restringido: boolean;
  confidencial: boolean;
}

/** Los 5 permisos de plataforma, en orden de catálogo. Mirrors `PlatformPermissionsState`. */
export interface PlatformPermissionsState {
  crear_proyectos: boolean;
  compartir_conversaciones: boolean;
  gestionar_fuentes_propias: boolean;
  marcar_no_relevante: boolean;
  ver_consumo: boolean;
}

/** Body de `PUT .../platform-permissions` — exactamente las 5 claves. Mirrors `PlatformPermissionsRequest`. */
export type PlatformPermissionsRequest = PlatformPermissionsState;

/** Response de `PUT`/`GET` de la configuración de un Nivel. Mirrors `PlatformPermissionsResponse`. */
export type PlatformPermissionsResponse = PlatformPermissionsState;

/** Una fila de la tabla paginada "acceso a otras áreas". Mirrors `OtherAreaAccessOut`. */
export interface OtherAreaAccessOut {
  area_id: string;
  area_name: string;
  access: SensitivityAccessState;
}

/**
 * Response de `GET /areas/{area_id}/levels/{level_number}` — la pantalla de
 * configuración completa de un Nivel en un request. Mirrors `GetLevelConfigResponse`.
 */
export interface GetLevelConfigResponse {
  level_id: string;
  area_id: string;
  /** Título de la pantalla. Viaja acá porque `GET /areas/{id}` exige un permiso destildable. */
  area_name: string;
  level_number: number;
  platform_permissions: PlatformPermissionsState;
  own_access: SensitivityAccessState;
  other_areas: OtherAreaAccessOut[];
  page: number;
  page_size: number;
  total: number;
}

/**
 * Body de `PUT /admin/permissions` — los 5 destildables. `configurar_roles_y_permisos`
 * (el mínimo, D5) está DELIBERADAMENTE ausente: es una constante del resolver,
 * nunca un campo que el cliente pueda nombrar. Mirrors `AdminPermissionsRequest`.
 */
export interface AdminPermissionsRequest {
  crear_editar_eliminar_areas: boolean;
  vincular_carpetas_drive: boolean;
  crear_editar_subareas: boolean;
  crear_editar_desactivar_usuarios: boolean;
  asignar_area_subarea_nivel: boolean;
}

/**
 * Response de `PUT`/`GET /admin/permissions` — el catálogo COMPLETO de 6
 * claves. `configurar_roles_y_permisos` SÍ está presente acá (a diferencia
 * del request): la pantalla lo renderiza visualmente deshabilitado, siempre
 * tildado, nunca ausente. Mirrors `AdminPermissionsResponse`.
 */
export interface AdminPermissionsResponse extends AdminPermissionsRequest {
  configurar_roles_y_permisos: boolean;
}

// ---------------------------------------------------------------------------
// Conversation sharing — POST /conversations/{id}/share
// (identity-authz-and-areas, design.md D10 — copy/snapshot, not shared access)
// ---------------------------------------------------------------------------

/** Body for the share endpoint. `recipient_user_id` is a `users.id`, the
 *  SAME id `GET /users/directory` returns — never an email or an OIDC subject. */
export interface ShareConversationRequest {
  recipient_user_id: string;
}

/** Response for the share endpoint — `id` is the newly created COPY's
 *  conversation id, owned by the recipient. */
export interface ShareConversationResponse {
  id: string;
}

// ---------------------------------------------------------------------------
// /personal-projects — el agrupador ESTRICTAMENTE PERSONAL (PR4)
// ---------------------------------------------------------------------------

/**
 * One personal project, exactly as every `/personal-projects` route returns it.
 *
 * NOT `CollectionInfo`. `CollectionInfo` (above) is a COLLECTION — the content
 * axis `GET /collections` serves and `useCollections`/`collectionStore`/
 * `CollectionSelector` consume. The two shapes overlap on `{id, name}`, so
 * pointing a collection call site at a personal project COMPILES CLEAN and
 * produces a screen that offers personal projects as an upload destination,
 * each of which 403s. The distinct type is what makes that a typecheck error
 * instead of a runtime one.
 *
 * `updated_at` is part of the contract, not a convenience: it is the field the
 * list order rests on, and the requirement
 * `el-orden-de-la-lista-viaja-en-la-respuesta` says an order the client cannot
 * reproduce from the payload MUST NOT be considered implemented.
 *
 * `pinned` is a BOOLEAN and stays one. §7.4 declares the ordering criterion
 * BETWEEN pinned projects out of scope and forbids inventing it in apply; a
 * `pinned_at` would express that total order by construction.
 */
export interface PersonalProject {
  id: string;
  name: string;
  pinned: boolean;
  /** ISO-8601 timestamp. The ordering field — see the note above. */
  updated_at: string;
}

/** Response body for `GET /personal-projects`. */
export interface ListPersonalProjectsResponse {
  projects: PersonalProject[];
}

// ---------------------------------------------------------------------------
// GET /drive-sync-events?collection_id=… — la bitacora de sync
// ---------------------------------------------------------------------------

/**
 * The CLOSED set of Drive sync event codes, mirrored BY HAND from
 * `apps/backend/src/mobeats_kb/application/services/drive_sync_events.py`.
 *
 * WHY A HAND-WRITTEN MIRROR IS SAFE HERE AND NOWHERE ELSE. It is not safe by
 * itself — the header of this file says these types are maintained manually, so
 * this union and the Python tuple can go stale TOGETHER and the typecheck stays
 * green. What makes it safe is
 * `tests/unit/lib/driveSyncEventsWireContract.test.ts`, which reads the Python
 * module and asserts EXACT SET EQUALITY against this union. Adding a code only
 * on the Python side turns that test red; there is no arrangement of these two
 * files that drifts quietly.
 *
 * The identifiers stay English snake_case (same rule as `SyncStatus`); the
 * Spanish copy lives in `lib/driveSyncEventCopy.ts` and is the ACCESSIBLE LABEL,
 * never the serialized value.
 *
 * The order below is the family order of the spec table — discovery, folder,
 * dispatch, governance, terminal failure, chunks — kept identical to the Python
 * tuple so a reviewer can diff the two side by side.
 */
export type DriveSyncEventCode =
  | "discovered_initial"
  | "discovered_feed"
  | "unattributed"
  | "tombstoned_skipped"
  | "folder_listing"
  | "folder_active"
  | "folder_listing_failed"
  | "folder_deferred_lock"
  | "dispatched"
  | "skipped_same_hash"
  | "repoint_failed"
  | "name_collision"
  | "budget_starved"
  | "suspended"
  | "lifted"
  | "removed_in_drive"
  | "access_lost"
  | "undetermined"
  | "cursor_held"
  | "cut_deferred_in_flight"
  | "fetch_failed"
  | "export_unsupported"
  | "too_large"
  | "change_isolated"
  | "chunks_archived"
  | "chunks_purged";

/** How loud one event is. Mirrors the Python `Severity` literal. */
export type DriveSyncEventSeverity = "info" | "warning" | "error";

/**
 * One row of the append-only log.
 *
 * `org_id` is DELIBERATELY ABSENT: the tenant is resolved server-side from the
 * session and the rows are already filtered by RLS, so publishing it would add a
 * tenant identifier to a payload that never needs one.
 *
 * `collection_id`, `file_id` and `source_id` are nullable BY DESIGN and each
 * null means something specific: `collection_id` is null exactly for
 * `unattributed` (a file under no linked folder — the case that today leaves no
 * trace at all), `file_id` is null for folder-level events, and `source_id` is
 * null while the file has not been materialized as a source yet.
 *
 * `seq` is the keyset tie-breaker, not a display field: a batch insert shares
 * one `occurred_at` (it is the transaction's `now()`), so without a monotonic
 * tie-break the page boundary would be ambiguous and rows would be dropped or
 * duplicated between pages.
 */
export interface DriveSyncEvent {
  id: string;
  seq: number;
  run_id: string;
  collection_id: string | null;
  file_id: string | null;
  source_id: string | null;
  code: DriveSyncEventCode;
  severity: DriveSyncEventSeverity;
  /** ISO-8601 timestamp. The chronological axis IS this field, never `last_seen_at`. */
  occurred_at: string;
  /** Truncated server-side to the declared maximum; never a full traceback. */
  message: string | null;
  /** Only the keys the code declares. Opaque to the UI, rendered as text. */
  payload: Record<string, unknown>;
  /**
   * The file's name, resolved server-side: the name the event recorded when it
   * was emitted, else the last segment of the file's current state path. The
   * key is ALWAYS present; `null` when neither exists or there is no file. It is
   * never the `file_id`, so the UI can fall back to the ID without guessing.
   */
  file_name: string | null;
}

/**
 * When the automatic Drive sync runs, published next to the page.
 *
 * `minutes_past_hour` comes from the same constant that registers the cron,
 * sorted ascending, and travels ALSO with `enabled: false`. The screen derives
 * its text from it (`lib/driveSyncSchedule.ts`); no interval is written in the
 * frontend.
 */
export interface DriveSyncSchedule {
  enabled: boolean;
  minutes_past_hour: number[];
}

/**
 * How the corpus runs of ONE drive of the selection are going, published next
 * to the page (mirrors `DriveSyncRunHealthOut`; the field set is pinned by
 * `driveSyncEventsWireContract.test.ts`).
 *
 * It describes the DRIVE, not the page, so it does not change with the cursor,
 * the file filter or the bucket. `alerting` is decided by the SERVER from the
 * threshold the worker logs at: the screen never writes a number of its own.
 * `last_run_id` is what the single-collection header counts page events of.
 *
 * Correction RESILIENCE-001: a cursor held indefinitely records `ok` runs, so
 * the streak never sees it. `held_runs` / `cursor_held_since` describe it, and
 * EACH cause carries its own server-computed boolean (`failures_alerting`,
 * `held_alerting`); `alerting` is their OR. The screen reads the booleans and
 * never compares a count against a number of its own.
 */
export interface DriveSyncRunHealth {
  drive_id: string;
  collection_ids: string[];
  consecutive_failures: number;
  /** ISO-8601 start of the oldest failed run of the streak; `null` without one. */
  failing_since: string | null;
  /** The error CLASS of the latest run, never raw text; `null` when it had none. */
  last_error_code: string | null;
  last_run_id: string;
  /** ISO-8601 start of the latest `ok` or `failed` corpus run. */
  last_run_at: string;
  last_outcome: "ok" | "failed";
  /** `ok` corpus runs that started after the cursor last moved. */
  held_runs: number;
  /** ISO-8601 instant the cursor last moved (or was created); `null` without a cursor. */
  cursor_held_since: string | null;
  failures_alerting: boolean;
  held_alerting: boolean;
  alerting: boolean;
}

/**
 * One keyset page of the log.
 *
 * THERE IS NO TOTAL, AND THAT IS THE POINT. `COUNT(*)` over a table with
 * unlimited retention is exactly the query that degrades, and an estimate would
 * be a number that lies. `next_cursor` is an OPAQUE encoding of
 * `(occurred_at, seq)`; the client passes it back untouched and never parses it.
 * A null `next_cursor` means there is no older page.
 */
export interface DriveSyncEventPage {
  events: DriveSyncEvent[];
  next_cursor: string | null;
  sync_schedule: DriveSyncSchedule;
  /** One entry per drive of the selection; the same on every page, filter and bucket. */
  run_health: DriveSyncRunHealth[];
}
