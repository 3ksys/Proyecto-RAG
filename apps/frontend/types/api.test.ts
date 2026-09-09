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
} from "./api.test-types";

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

    // ConversationDetail carries turns[].
    expect(conversationDetail.turns).toHaveLength(2);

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
