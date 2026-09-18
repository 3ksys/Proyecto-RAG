/**
 * Typecheck fixtures for types/api.ts (task 0.4 [TEST]).
 *
 * Strategy: construct each type with the exact shape mirroring the backend contract.
 * tsc --noEmit validates these. Wrong shapes MUST fail tsc (verified by comments).
 *
 * These are NOT runtime tests — they are compiled by tsc as part of `npm run typecheck`.
 * Vitest also runs a minimal test here to confirm the file loads and the fixtures are valid.
 *
 * Run: npm run typecheck   (tsc --noEmit exits 0 iff all shapes are correct)
 */

import type {
  QueryRequest,
  QueryResponse,
  QuerySource,
  QueryUsage,
  ValidateRequest,
  ValidateResponse,
  CreateSourceRequest,
  CreateSourceResponse,
  SourceConfig,
  GoogleDriveConfig,
  OpenProjectConfig,
  TranscriptConfig,
  VideoConfig,
  ManualConfig,
  Claims,
  ProblemDetail,
  SourceSummary,
  ListSourcesResponse,
  SourceStatus,
  SyncStatus,
  Conversation,
  ConversationDetail,
  ConversationTurn,
} from "./api";

// ---------------------------------------------------------------------------
// QueryRequest — correct shape
// ---------------------------------------------------------------------------
const queryReq: QueryRequest = {
  scope_kind: "general",
  question: "What is the project status?",
  top_k: 10,
  conversation_id: null,
};

// An area-scoped request carries its area beside the kind.
const queryReqArea: QueryRequest = {
  scope_kind: "area",
  area_id: "area-1",
  question: "What is the project status?",
  conversation_id: null,
};
void queryReqArea;

// QueryRequest minimal (top_k is optional; conversation_id is required —
// explicit null for a brand-new conversation, figma-conversation-domain 1.1/1.2)
// `scope_kind` is optional too: absent resolves to General server-side.
const queryReqMinimal: QueryRequest = {
  question: "Hello",
  conversation_id: null,
};

// PR3c unidad 3.5 — `project_id` is NOT a POST /query body field. Same guard as
// CreateSourceRequest below: the whole point of removing it is that a leftover
// would be dropped in silence, so nothing at runtime can catch a regression here.
const _badQueryRequest: QueryRequest = {
  scope_kind: "general",
  question: "Hello",
  conversation_id: null,
  // @ts-expect-error project_id must not be a QueryRequest body field
  project_id: "proj-abc",
};
void _badQueryRequest;

// ---------------------------------------------------------------------------
// QuerySource — correct shape
// ---------------------------------------------------------------------------
const querySource: QuerySource = {
  source_url: "https://drive.google.com/doc/123",
  chunk_index: 0,
};

// ---------------------------------------------------------------------------
// QueryUsage — correct shape
// ---------------------------------------------------------------------------
const queryUsage: QueryUsage = {
  input_tokens: 2000,
  output_tokens: 500,
  total_tokens: 2500,
  cost_usd: 0.0135,
  model: "us.anthropic.claude-sonnet-4-6",
};

// model is string | null — null is valid
const queryUsageNullModel: QueryUsage = {
  input_tokens: 100,
  output_tokens: 50,
  total_tokens: 150,
  cost_usd: 0.0009,
  model: null,
};

// ---------------------------------------------------------------------------
// QueryResponse — correct shape
// ---------------------------------------------------------------------------
const queryResp: QueryResponse = {
  answer: "The project is on track.",
  sources: [querySource],
  status: "ok",
  confidence: 0.85,
  usage: queryUsage,
  conversation_id: "conv-legacy-1",
  message_id: "msg-legacy-1",
};

const queryRespNull: QueryResponse = {
  answer: null,
  sources: [],
  status: "ok",
  confidence: null,
  usage: null,
  conversation_id: "conv-legacy-2",
  message_id: "msg-legacy-2",
};

const queryRespLowConf: QueryResponse = {
  answer: "No context found.",
  sources: [],
  status: "ok",
  confidence: 0.0,
  usage: null,
  conversation_id: "conv-legacy-3",
  message_id: "msg-legacy-3",
};

// ---------------------------------------------------------------------------
// QueryRequest / QueryResponse — conversation identity fields (figma-conversation-domain 1.1/1.2)
// ---------------------------------------------------------------------------
const queryReqWithConversation: QueryRequest = {
  scope_kind: "general",
  question: "What is the project status?",
  top_k: 10,
  conversation_id: null,
};

const queryReqFollowUp: QueryRequest = {
  scope_kind: "general",
  question: "And after that?",
  conversation_id: "conv-1",
};

const queryRespWithIdentity: QueryResponse = {
  answer: "The project is on track.",
  sources: [querySource],
  status: "ok",
  confidence: 0.85,
  usage: queryUsage,
  conversation_id: "conv-1",
  message_id: "msg-1",
};

// ---------------------------------------------------------------------------
// Conversation / ConversationDetail / ConversationTurn — figma-conversation-domain 1.1/1.2
// ---------------------------------------------------------------------------
// A GROUPED conversation: `project_id` names the personal project the owner put
// it in. UC-P3 ("quitar del proyecto") needs this half of the pair and the
// client cannot reconstruct it from anything else the API returned.
const conversation: Conversation = {
  id: "conv-1",
  title: "First conversation",
  updated_at: "2026-08-21T00:00:00Z",
  message_count: 2,
  project_id: "pp-1",
  scope_kind: "general",
  area_id: null,
  area_name: null,
};

// An UNGROUPED conversation carries an EXPLICIT null, not an absent key. That is
// the whole point of typing the field `string | null` rather than optional:
// `undefined` would collapse "not grouped" into "the server did not send it",
// and that is exactly the distinction the row's menu decides on.
const conversationUngrouped: Conversation = {
  id: "conv-2",
  title: "Not in any project",
  updated_at: "2026-08-21T00:02:00Z",
  message_count: 0,
  project_id: null,
  scope_kind: "general",
  area_id: null,
  area_name: null,
};

// NEGATIVE fixture — `project_id` is REQUIRED. Kept on ONE line so the type
// error lands on the line immediately after the directive.
// @ts-expect-error Conversation must carry project_id
const _badConversationWithoutProjectId: Conversation = { id: "conv-3", title: "x", updated_at: "2026-08-21T00:00:00Z", message_count: 0 };

// NEGATIVE fixture — `project_id` must be `string | null`, never `undefined`.
// An optional field would accept this and make the two states indistinguishable.
// @ts-expect-error project_id must not be undefined
const _badConversationUndefinedProjectId: Conversation = { id: "conv-4", title: "x", updated_at: "2026-08-21T00:00:00Z", message_count: 0, project_id: undefined };

// ConversationTurn — answer is nullable (RAG failure), both confidence fields present.
const conversationTurnAnswered: ConversationTurn = {
  id: "turn-1",
  turn_index: 0,
  question: "What is a chord?",
  answer: "A chord is a set of notes.",
  confidence: 0.82,
  retrieval_agreement: 0.82,
  sources: [querySource],
  usage: queryUsage,
  created_at: "2026-08-21T00:00:00Z",
};

const conversationTurnNullAnswer: ConversationTurn = {
  id: "turn-2",
  turn_index: 1,
  question: "What about tabular aggregation?",
  answer: null,
  confidence: null,
  retrieval_agreement: null,
  sources: [],
  usage: null,
  created_at: "2026-08-21T00:01:00Z",
};

const conversationDetail: ConversationDetail = {
  id: "conv-1",
  title: "First conversation",
  updated_at: "2026-08-21T00:01:00Z",
  scope_kind: "general",
  area_id: null,
  turns: [conversationTurnAnswered, conversationTurnNullAnswer],
};

// NEGATIVE fixture — ConversationTurn.confidence must be number|null, never a
// string (mirrors both confidence fields). Kept on ONE line so the type error
// lands on the line immediately after the directive (see comment convention
// above for _badQueryUsage).
// @ts-expect-error confidence must not be a string
const _badConversationTurnConfidence: ConversationTurn = { id: "turn-x", turn_index: 0, question: "q", answer: "a", confidence: "high", retrieval_agreement: 0.5, sources: [], usage: null, created_at: "2026-08-21T00:00:00Z" };

// ---------------------------------------------------------------------------
// ValidateRequest — correct shape
// ---------------------------------------------------------------------------
const validateReq: ValidateRequest = {
  collection_id: "proj-123",
  test_case: { title: "Test case 1", steps: [] },
};

// ---------------------------------------------------------------------------
// ValidateResponse — correct shape
// ---------------------------------------------------------------------------
const validateResp: ValidateResponse = {
  is_valid: true,
  issues: [],
  status: "ok",
  suggestions: ["Consider adding more steps"],
  confidence: 0.9,
};

const validateRespNull: ValidateResponse = {
  is_valid: null,
  issues: [],
  status: "not_implemented_until_b5",
  suggestions: null,
  confidence: null,
};

// ---------------------------------------------------------------------------
// SourceConfig — discriminated union, all 5 types
// ---------------------------------------------------------------------------
const googleDriveConfig: GoogleDriveConfig = {
  type: "google_drive",
  folder_id: "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms",
};

const openProjectConfig: OpenProjectConfig = {
  type: "openproject",
  project_identifier: "my-project",
  api_url: "https://openproject.example.com",
};

const transcriptConfig: TranscriptConfig = {
  type: "transcript",
  meeting_id: "meet-456",
};

const videoConfig: VideoConfig = {
  type: "video",
  video_url: "https://example.com/video.mp4",
};

const manualConfig: ManualConfig = {
  type: "manual",
  filename: "spec.pdf",
  content_type: "application/pdf",
};

// All assignable to the union
const configs: SourceConfig[] = [
  googleDriveConfig,
  openProjectConfig,
  transcriptConfig,
  videoConfig,
  manualConfig,
];

// ---------------------------------------------------------------------------
// CreateSourceRequest — correct shape
// ---------------------------------------------------------------------------
const createSourceReq: CreateSourceRequest = {
  name: "Google Drive — Product Specs",
  config: googleDriveConfig,
};

const createSourceReqManual: CreateSourceRequest = {
  name: "Manual Upload",
  config: manualConfig,
};

// ---------------------------------------------------------------------------
// CreateSourceResponse — correct shape
// ---------------------------------------------------------------------------
const createSourceResp: CreateSourceResponse = {
  source_id: "550e8400-e29b-41d4-a716-446655440000",
  job_id: "660e8400-e29b-41d4-a716-446655440001",
  status: "queued",
};

// ---------------------------------------------------------------------------
// Claims — correct shape (mirrors auth_port.py Claims dataclass)
// ---------------------------------------------------------------------------
const claims: Claims = {
  sub: "user-uuid-123",
  org_id: "org-456",
  jti: "jti-abc-123",
  exp: 1717000000,
  // PR2b: el eje de autorizacion del sujeto reemplaza a `project_ids`/`roles`.
  is_admin: false,
  platform_permissions: ["gestionar_fuentes_propias"],
  admin_permissions: [],
};

// ---------------------------------------------------------------------------
// ProblemDetail — RFC 7807
// ---------------------------------------------------------------------------
const problemDetail: ProblemDetail = {
  type: "https://mobeats.io/errors/unauthorized",
  title: "Unauthorized",
  status: 401,
  detail: "Bearer token missing or invalid",
  instance: "/query",
};

const problemDetail403: ProblemDetail = {
  type: "https://mobeats.io/errors/forbidden",
  title: "Forbidden",
  status: 403,
  detail: "Insufficient permissions for project proj-1",
};

// ---------------------------------------------------------------------------
// Exhaustive narrowing — verify discriminated union narrows correctly
// ---------------------------------------------------------------------------
function getConfigDetail(config: SourceConfig): string {
  switch (config.type) {
    case "google_drive":
      return config.folder_id; // only available on GoogleDriveConfig
    case "openproject":
      return `${config.project_identifier}@${config.api_url}`; // openproject fields
    case "transcript":
      return config.meeting_id;
    case "video":
      return config.video_url;
    case "manual":
      return `${config.filename} (${config.content_type})`;
  }
}

// Verify the function works at compile time
const _detail1 = getConfigDetail(googleDriveConfig);
const _detail2 = getConfigDetail(openProjectConfig);
const _detail3 = getConfigDetail(transcriptConfig);
const _detail4 = getConfigDetail(videoConfig);
const _detail5 = getConfigDetail(manualConfig);

// ---------------------------------------------------------------------------
// NEGATIVE fixtures — these WRONG shapes MUST fail tsc. `@ts-expect-error` asserts
// the type error EXISTS; if a type drifts to ACCEPT the wrong shape, the directive
// becomes "unused" and tsc fails. THIS is the drift guardrail (AD-B6-5) — the
// positive fixtures alone only prove correct shapes compile, not that wrong ones break.
// ---------------------------------------------------------------------------

// openproject uses project_identifier + api_url, NOT the legacy api_key
// All required fields are present; the ONLY error is the excess `api_key` field.
// @ts-expect-error excess legacy api_key field must be rejected
const _badOpenProject: OpenProjectConfig = { type: "openproject", project_identifier: "p", api_url: "u", api_key: "y" };

// manual uses filename + content_type, NOT a `text` field
// All required fields are present; the ONLY error is the excess `text` field.
// @ts-expect-error excess legacy text field must be rejected
const _badManual: ManualConfig = { type: "manual", filename: "f", content_type: "c", text: "x" };

// CreateSourceRequest is {name, config} only — collection_id goes in the URL, NOT the body
// @ts-expect-error collection_id must not be a CreateSourceRequest body field
const _badCreateSource: CreateSourceRequest = { name: "x", config: googleDriveConfig, collection_id: "p" };

// QuerySource requires source_url
// @ts-expect-error missing source_url must be rejected
const _badQuerySource: QuerySource = { chunk_index: 0 };

// confidence is number | null, never string
// @ts-expect-error confidence must not be a string
const _badQueryResp: QueryResponse = { answer: "x", sources: [], status: "ok", confidence: "high", usage: null, conversation_id: "c", message_id: "m" };

// usage.cost_usd is number, never string. All other usage fields are valid;
// the ONLY error is cost_usd being a string. Kept on ONE line so the type error
// lands on the line immediately after the directive (multiline literals shift the
// error onto the offending property line, leaving the directive unused).
// @ts-expect-error usage.cost_usd must not be a string
const _badQueryUsage: QueryResponse = { answer: "x", sources: [], status: "ok", confidence: 0.5, usage: { input_tokens: 1, output_tokens: 1, total_tokens: 2, cost_usd: "caro", model: null }, conversation_id: "c", message_id: "m" };

// ---------------------------------------------------------------------------
// SourceStatus — valid union literal values (T2-04)
// ---------------------------------------------------------------------------
const statusQueued: SourceStatus = "queued";
const statusProcessing: SourceStatus = "processing";
const statusCompleted: SourceStatus = "completed";
const statusFailed: SourceStatus = "failed";
const statusPendingTranscription: SourceStatus = "pending_transcription";

// ---------------------------------------------------------------------------
// SourceSummary — positive fixture (T2-04)
// ---------------------------------------------------------------------------
const sourceSummary: SourceSummary = {
  name: "Meeting Notes Q1",
  type: "manual",
  status: "completed",
  chunk_count: 12,
  id: "src-1",
};

const sourceSummaryZeroChunks: SourceSummary = {
  name: "Draft Upload",
  type: "google_drive",
  status: "queued",
  chunk_count: 0,
  id: "src-2",
};

// ---------------------------------------------------------------------------
// ListSourcesResponse — positive fixture (T2-04)
// ---------------------------------------------------------------------------
const listSourcesResponse: ListSourcesResponse = {
  sources: [sourceSummary, sourceSummaryZeroChunks],
};

const listSourcesResponseEmpty: ListSourcesResponse = {
  sources: [],
};

// ---------------------------------------------------------------------------
// SyncStatus — the CLOSED set the backend publishes (drive-shared-drive-sync,
// task 3.12). It MUST NOT be `string`: a `string` does not force the UI to
// contemplate every case, which is exactly what is needed for
// `removed_in_drive` not to end up rendered as something else.
// ---------------------------------------------------------------------------
const syncStatuses: SyncStatus[] = [
  "not_synced",
  "pending",
  "synced",
  "suspended_by_move",
  "removed_in_drive",
  "access_lost",
  "ingestion_error",
];

// @ts-expect-error a value outside the closed set must not compile
const _badSyncStatus: SyncStatus = "suspended";
void _badSyncStatus;

// The same guard one level up: the field on the wire type, not the alias.
const _badSourceSummarySyncStatus: SourceSummary = {
  name: "x",
  type: "google_drive",
  status: "completed",
  chunk_count: 0,
  id: "src-x",
  // @ts-expect-error `sync_status` only accepts the published closed set
  sync_status: "sincronizada",
};

// A source under Drive governance carries both new fields; `relative_path`
// arrives ALREADY TRIMMED of its sensitivity segment (backend D19), so
// "Confidencial" never appears in a value this type can hold.
const sourceSummarySynced: SourceSummary = {
  name: "Acuerdo marco",
  type: "google_drive",
  status: "completed",
  chunk_count: 12,
  id: "src-3",
  sync_status: "suspended_by_move",
  relative_path: "Contratos/acuerdo.docx",
};

// GoogleDriveConfig now mirrors the backend's file identity (task 3.2). The
// three are OPTIONAL for the same reason they are optional there: a manually
// created `google_drive` source has none.
const googleDriveConfigWithFileIdentity: GoogleDriveConfig = {
  type: "google_drive",
  folder_id: "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms",
  file_id: "9zY",
  drive_id: "0AF",
  relative_path: "Confidencial/Contratos/acuerdo.docx",
};

// ---------------------------------------------------------------------------
// NEGATIVE fixtures — SourceSummary (T2-04 @ts-expect-error guards)
// ---------------------------------------------------------------------------

// extra field rejected — SourceSummary has no `extra` field
// `id` is present so this fails ONLY for the excess-field reason, not a missing `id`.
// @ts-expect-error excess field `extra` must be rejected by SourceSummary
const _badSourceSummaryExtraField: SourceSummary = { name: "x", type: "manual", status: "completed", chunk_count: 1, id: "src-x", extra: "bad" };

// invalid status string not in union
// `id` is present so this fails ONLY for the invalid-status reason, not a missing `id`.
// @ts-expect-error status "unknown_status" is not in SourceStatus union
const _badSourceSummaryInvalidStatus: SourceSummary = { name: "x", type: "manual", status: "unknown_status", chunk_count: 0, id: "src-x" };

// chunk_count must be number, not string
// `id` is present so this fails ONLY for the chunk_count reason, not a missing `id`.
// @ts-expect-error chunk_count must be a number, not a string
const _badSourceSummaryChunkCountString: SourceSummary = { name: "x", type: "manual", status: "completed", chunk_count: "twelve", id: "src-x" };

// ---------------------------------------------------------------------------
// Export all fixtures to prevent "unused variable" errors
// (tsc strict mode flags unused locals)
// ---------------------------------------------------------------------------
export {
  queryReq,
  queryReqMinimal,
  queryReqWithConversation,
  queryReqFollowUp,
  queryRespWithIdentity,
  conversation,
  conversationUngrouped,
  _badConversationWithoutProjectId,
  _badConversationUndefinedProjectId,
  conversationDetail,
  conversationTurnAnswered,
  conversationTurnNullAnswer,
  _badConversationTurnConfidence,
  querySource,
  queryUsage,
  queryUsageNullModel,
  queryResp,
  queryRespNull,
  queryRespLowConf,
  validateReq,
  validateResp,
  validateRespNull,
  googleDriveConfig,
  openProjectConfig,
  transcriptConfig,
  videoConfig,
  manualConfig,
  configs,
  createSourceReq,
  createSourceReqManual,
  createSourceResp,
  claims,
  problemDetail,
  problemDetail403,
  getConfigDetail,
  _detail1,
  _detail2,
  _detail3,
  _detail4,
  _detail5,
  _badOpenProject,
  _badManual,
  _badCreateSource,
  _badQuerySource,
  _badQueryResp,
  _badQueryUsage,
  // T2-04 SourceSummary / SourceStatus fixtures
  statusQueued,
  statusProcessing,
  statusCompleted,
  statusFailed,
  statusPendingTranscription,
  sourceSummary,
  sourceSummaryZeroChunks,
  listSourcesResponse,
  listSourcesResponseEmpty,
  _badSourceSummaryExtraField,
  _badSourceSummaryInvalidStatus,
  _badSourceSummaryChunkCountString,
  // drive-shared-drive-sync task 3.12
  syncStatuses,
  _badSyncStatus,
  _badSourceSummarySyncStatus,
  sourceSummarySynced,
  googleDriveConfigWithFileIdentity,
};
