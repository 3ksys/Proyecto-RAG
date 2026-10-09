import { describe, it, expect } from "vitest";
import {
  queryReq,
  queryResp,
  queryRespNull,
  validateReq,
  validateResp,
  createSourceReq,
  createSourceResp,
  claims,
  problemDetail,
  configs,
  getConfigDetail,
  googleDriveConfig,
  openProjectConfig,
  transcriptConfig,
  videoConfig,
  manualConfig,
  queryReqWithConversation,
  queryReqFollowUp,
  queryRespWithIdentity,
  conversation,
  conversationUngrouped,
  conversationDetail,
  conversationTurnAnswered,
  conversationTurnNullAnswer,
  conversationTurnHidden,
  conversationSelection,
  queryReqSelection,
  syncStatuses,
  sourceSummarySynced,
  googleDriveConfigWithFileIdentity,
  conversationTurnNotVoted,
} from "./api.test-types";
import { SYNC_STATUS_LABELS, syncStatusLabel } from "@/lib/syncStatus";

/**
 * Runtime verification that the type fixtures are valid objects.
 * The REAL type safety is enforced by tsc (npm run typecheck).
 * These tests confirm the fixture file imports cleanly and values are correct.
 */
describe("types/api.ts — fixture runtime checks (task 0.4)", () => {
  it("QueryRequest has required fields", () => {
    expect(queryReq.question).toBeTruthy();
    expect(queryReq.top_k).toBe(10);
  });

  // PR3c follow-up. `project_id` used to be the whole axis of POST /query; the
  // backend removed it (`api/schemas/query.py`) because a scope is 0..N
  // collections and a scalar cannot name one. The runtime assertion below is
  // NOT redundant with the typecheck: `tsc` erases at build time, so only an
  // executed `in` check proves the FIXTURE — the thing this file exists to keep
  // honest — actually stopped carrying the field. The compile-time half is the
  // `@ts-expect-error` in api.test-types.ts.
  it("QueryRequest declares a scope and carries no scalar collection id", () => {
    expect(queryReq.scope_kind).toBe("general");
    expect("project_id" in queryReq).toBe(false);
  });

  it("QueryResponse with answer and sources", () => {
    expect(queryResp.answer).toBe("The project is on track.");
    expect(queryResp.sources).toHaveLength(1);
    expect(queryResp.sources[0].source_url).toContain("drive.google.com");
    expect(queryResp.sources[0].chunk_index).toBe(0);
    expect(queryResp.confidence).toBeGreaterThan(0);
  });

  it("QueryResponse allows null answer and null confidence", () => {
    expect(queryRespNull.answer).toBeNull();
    expect(queryRespNull.confidence).toBeNull();
    expect(queryRespNull.sources).toHaveLength(0);
  });

  it("ValidateRequest has collection_id and test_case", () => {
    expect(validateReq.collection_id).toBeTruthy();
    expect(validateReq.test_case).toBeTypeOf("object");
  });

  it("ValidateResponse has is_valid and issues", () => {
    expect(validateResp.is_valid).toBe(true);
    expect(validateResp.issues).toHaveLength(0);
  });

  it("SourceConfig discriminated union covers all 5 types", () => {
    expect(configs).toHaveLength(5);
    const types = configs.map((c) => c.type);
    expect(types).toContain("google_drive");
    expect(types).toContain("openproject");
    expect(types).toContain("transcript");
    expect(types).toContain("video");
    expect(types).toContain("manual");
  });

  it("GoogleDriveConfig has folder_id", () => {
    expect(googleDriveConfig.type).toBe("google_drive");
    expect(googleDriveConfig.folder_id).toBeTruthy();
  });

  it("OpenProjectConfig has project_identifier and api_url", () => {
    expect(openProjectConfig.type).toBe("openproject");
    expect(openProjectConfig.project_identifier).toBeTruthy();
    expect(openProjectConfig.api_url).toContain("http");
  });

  it("TranscriptConfig has meeting_id", () => {
    expect(transcriptConfig.type).toBe("transcript");
    expect(transcriptConfig.meeting_id).toBeTruthy();
  });

  it("VideoConfig has video_url", () => {
    expect(videoConfig.type).toBe("video");
    expect(videoConfig.video_url).toContain("http");
  });

  it("ManualConfig has filename and content_type", () => {
    expect(manualConfig.type).toBe("manual");
    expect(manualConfig.filename).toBeTruthy();
    expect(manualConfig.content_type).toContain("/");
  });

  it("CreateSourceRequest contains name and config", () => {
    expect(createSourceReq.name).toBeTruthy();
    expect(createSourceReq.config.type).toBe("google_drive");
  });

  it("CreateSourceResponse has source_id, job_id, status=queued", () => {
    expect(createSourceResp.source_id).toBeTruthy();
    expect(createSourceResp.job_id).toBeTruthy();
    expect(createSourceResp.status).toBe("queued");
  });

  it("Claims has sub, org_id, jti, exp y el eje de autorizacion del sujeto", () => {
    expect(claims.sub).toBeTruthy();
    expect(claims.org_id).toBeTruthy();
    expect(claims.jti).toBeTruthy();
    expect(claims.exp).toBeGreaterThan(0);
    // PR2b: `project_ids`/`roles` salieron de `Claims`. La asercion se reapunta
    // al eje que SI decide algo, y se hace sobre las claves AUSENTES tambien:
    // un `Claims` que siguiera declarandolas transportaria el contrato viejo.
    expect("project_ids" in claims).toBe(false);
    expect("roles" in claims).toBe(false);
    expect(typeof claims.is_admin).toBe("boolean");
    expect(Array.isArray(claims.platform_permissions)).toBe(true);
    expect(Array.isArray(claims.admin_permissions)).toBe(true);
  });

  it("ProblemDetail has RFC 7807 shape", () => {
    expect(problemDetail.type).toContain("http");
    expect(problemDetail.title).toBeTruthy();
    expect(problemDetail.status).toBe(401);
    expect(problemDetail.detail).toBeTruthy();
  });

  it("test_conversation_turn_type_has_nullable_answer_and_both_confidence_fields", () => {
    // QueryRequest gains conversation_id: string | null.
    expect(queryReqWithConversation.conversation_id).toBeNull();
    expect(queryReqFollowUp.conversation_id).toBe("conv-1");

    // QueryResponse gains conversation_id/message_id (both required strings).
    expect(queryRespWithIdentity.conversation_id).toBe("conv-1");
    expect(queryRespWithIdentity.message_id).toBe("msg-1");

    // Conversation summary shape.
    expect(conversation.id).toBe("conv-1");
    expect(conversation.title).toBe("First conversation");
    expect(conversation.message_count).toBe(2);

    // ConversationDetail carries turns[] — two visible and the hidden marker.
    expect(conversationDetail.turns).toHaveLength(3);

    // ConversationTurn: answer is nullable, both confidence fields present.
    expect(conversationTurnAnswered.answer).toBe("A chord is a set of notes.");
    expect(conversationTurnAnswered.confidence).toBe(0.82);
    expect(conversationTurnAnswered.retrieval_agreement).toBe(0.82);

    expect(conversationTurnNullAnswer.answer).toBeNull();
    expect(conversationTurnNullAnswer.confidence).toBeNull();
    expect(conversationTurnNullAnswer.retrieval_agreement).toBeNull();
  });

  it("getConfigDetail narrows the discriminated union correctly", () => {
    expect(getConfigDetail(googleDriveConfig)).toBe(googleDriveConfig.folder_id);
    expect(getConfigDetail(transcriptConfig)).toBe(transcriptConfig.meeting_id);
    expect(getConfigDetail(videoConfig)).toBe(videoConfig.video_url);
    expect(getConfigDetail(manualConfig)).toContain(manualConfig.filename);
  });
});

describe("Conversation — the personal grouper travels in the row", () => {
  /**
   * The RUNTIME half, and it is NOT redundant with the typecheck.
   *
   * `tsc` erases at build time, so the `@ts-expect-error` fixtures prove the
   * INTERFACE requires `project_id` and nothing more. Only an executed `in`
   * check proves the FIXTURE — the thing this file exists to keep honest —
   * actually stopped mirroring the old four-field shape. This repo already paid
   * for that distinction once, with `project_id` on `QueryRequest` just above.
   */
  it("Conversation carries the personal project grouping id", () => {
    expect("project_id" in conversation).toBe(true);
    expect(conversation.project_id).toBe("pp-1");
  });

  // streaming-e-hilo-de-conversacion: the runtime half of the `feedback` fixtures —
  // tsc erases, only an executed `in` proves the FIXTURE mirrors the current shape.
  it("a visible turn carries its feedback", () => {
    expect("feedback" in conversationTurnAnswered).toBe(true);
    expect(conversationTurnAnswered.hidden === false && conversationTurnAnswered.feedback).toEqual({ value: "down", comment: "x" });
    expect("feedback" in conversationTurnNotVoted).toBe(true);
    expect(conversationTurnNotVoted.feedback).toBeNull();
  });

  it("an ungrouped Conversation carries an explicit null, not an absent key", () => {
    // Both halves are load-bearing. `=== null` alone passes for a fixture that
    // omits the key (`undefined === null` is false, but `toBeNull` on a missing
    // property would already have failed) — asserting the key's PRESENCE is what
    // distinguishes "the server said not grouped" from "the server said
    // nothing", which is the state UC-P3 decides on.
    expect("project_id" in conversationUngrouped).toBe(true);
    expect(conversationUngrouped.project_id).toBeNull();
  });
});

describe("consulta-multi-area-coleccion — the fixtures carry the new scope contract", () => {
  // Runtime halves of the `@ts-expect-error` fixtures in api.test-types.ts: tsc
  // erases, so only an executed check proves the FIXTURES moved to the new shape.
  it("a General row carries an explicit empty scope_entries, not an absent key", () => {
    expect("scope_entries" in conversation).toBe(true);
    expect(conversation.scope_entries).toEqual([]);
    expect("area_id" in conversation).toBe(false);
  });

  it("a selection request names areas and sensitivities, never a collection id", () => {
    expect(queryReqSelection.scope_kind).toBe("selection");
    expect(JSON.stringify(queryReqSelection)).not.toContain("collection");
    expect(conversationSelection.scope_entries.map((e) => e.area_name)).toEqual([
      "Tecnología",
      "Marketing",
    ]);
  });

  it("the hidden-turn marker keeps its place and carries no content", () => {
    expect(conversationTurnHidden.hidden).toBe(true);
    expect(conversationTurnHidden.turn_index).toBe(2);
    expect(conversationTurnHidden.question).toBeNull();
    expect(conversationTurnHidden.answer).toBeNull();
    expect(conversationTurnHidden.sources).toBeNull();
    expect(conversationDetail.turns.map((t) => t.hidden)).toEqual([false, false, true]);
  });
});


/**
 * SyncStatus — drive-shared-drive-sync, task 3.12.
 *
 * The compile-time half lives in `api.test-types.ts` (`@ts-expect-error` on a
 * value outside the closed set). The runtime half below is NOT redundant with
 * it: `tsc` erases at build time, and the ONE property that has to survive into
 * the running app is that the label map the table renders from has an entry for
 * every published value. A `SyncStatus` widened to `string` would still compile
 * `Record<SyncStatus, string>` with any subset of keys, so a missing state would
 * render blank while the typecheck stayed green.
 */
describe("SyncStatus — the closed set the sync column renders from", () => {
  it("test_sync_status_type_rejects_a_value_outside_the_closed_set", () => {
    // `_badSyncStatus` is typed `SyncStatus` and assigned "suspended" — an
    // INTERNAL state name, the most plausible wrong value — under a
    // `@ts-expect-error`. If `SyncStatus` ever became `string`, the assignment
    // would stop erroring and tsc would fail on the now-unused directive, so
    // `npm run typecheck` is the executable half of this assertion.
    expect(syncStatuses).toHaveLength(7);
    expect(new Set(syncStatuses).size).toBe(7);
    expect(syncStatuses).toEqual([
      "not_synced",
      "pending",
      "synced",
      "suspended_by_move",
      "removed_in_drive",
      "access_lost",
      "ingestion_error",
    ]);
  });

  it("test_sync_status_label_map_covers_every_published_value", () => {
    expect(Object.keys(SYNC_STATUS_LABELS).sort()).toEqual([...syncStatuses].sort());
  });

  it("test_sync_status_labels_are_all_distinct", () => {
    const labels = Object.values(SYNC_STATUS_LABELS);
    expect(new Set(labels).size).toBe(labels.length);
  });

  it("test_removed_in_drive_label_differs_from_suspended_by_move", () => {
    // C1, load-bearing: under R2 the raw copy survives BOTH, so the label is
    // the only thing that tells the Admin which action the row needs.
    expect(SYNC_STATUS_LABELS.removed_in_drive).toBe("Eliminada en Drive");
    expect(SYNC_STATUS_LABELS.suspended_by_move).toBe("Suspendida por movimiento");
    expect(SYNC_STATUS_LABELS.removed_in_drive).not.toBe(SYNC_STATUS_LABELS.suspended_by_move);
  });

  it("test_sync_status_label_of_a_missing_value_says_unknown_not_not_synced", () => {
    // A response that predates the field must not be rendered as "No
    // sincronizada": that is a CLAIM about the source, and we do not have it.
    expect(syncStatusLabel(undefined)).toBe("Sin estado de sincronización");
    expect(syncStatusLabel(undefined)).not.toBe(SYNC_STATUS_LABELS.not_synced);
  });

  it("test_sync_status_label_resolves_each_published_value", () => {
    for (const status of syncStatuses) {
      expect(syncStatusLabel(status)).toBe(SYNC_STATUS_LABELS[status]);
    }
  });

  it("test_source_summary_carries_the_trimmed_relative_path", () => {
    expect(sourceSummarySynced.relative_path).toBe("Contratos/acuerdo.docx");
    expect(sourceSummarySynced.relative_path).not.toContain("Confidencial");
  });

  it("test_google_drive_config_mirrors_the_backend_file_identity", () => {
    expect(googleDriveConfigWithFileIdentity.file_id).toBe("9zY");
    expect(googleDriveConfigWithFileIdentity.drive_id).toBe("0AF");
    // The CONFIG keeps the complete path — it mirrors `sources.config`, which
    // the backend stores untrimmed. Only the LISTING response is trimmed.
    expect(googleDriveConfigWithFileIdentity.relative_path).toBe(
      "Confidencial/Contratos/acuerdo.docx"
    );
  });
});
