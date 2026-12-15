/**
 * authStore.test.ts — RED first, then GREEN.
 *
 * identity-authz-and-areas (frontend-auth delta, requirement jwt-decodificado-a-claims):
 * `setSession` no longer reads `org_id`/`project_ids`/`roles` from the JWT payload — it
 * decodes ONLY identity fields (`sub`, `jti`, `exp`) synchronously, then calls
 * `GET /me` to resolve permissions from the database. This makes `setSession` async
 * and introduces the 'resolving' status: token valid, permissions in flight.
 *
 * Spec requirement: token-en-memoria-nunca-localStorage, jwt-decodificado-a-claims
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import {
  createAuthStore,
  rehydrateFromSessionStorage,
  ME_REQUEST_TIMEOUT_MS,
  SESSION_STORAGE_KEY,
  type AuthStore,
} from "@/stores/authStore";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { StoreApi } from "zustand";
import type { MeResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Helpers — build valid JWTs (identity only) and mock GET /me via global fetch.
// ---------------------------------------------------------------------------

const VALID_JWT = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });

const ME_ACTIVE: MeResponse = {
  org_id: "org-1",
  status: "active",
  // PR2b: el eje de acceso viaja en la fixture y no en `mockMe`, porque hay
  // tests que la resuelven a mano (el del estado `resolving` pasa el body a un
  // `resolvePending`, sin tocar `mockMe`). Sin esto, ese test observa
  // correctamente el `resolving` intermedio y despues falla en el `authed`
  // final, con un sintoma que apunta al estado equivocado.
  area_access: [{ area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"] , is_own_area: false }],
};

/** Stubs global fetch to answer GET /me with the given response body/status. */
/**
 * PR2b: el default de `area_access` es NO VACIO, y hace falta.
 *
 * El gate de sesion pasó de tres disyuntos a dos (`is_admin` o `area_access` no
 * vacio): el tercero, `project_ids`, murio con `role_grants`. Decenas de tests
 * de este archivo mockean `/me` sin nombrar ningun eje de acceso porque lo que
 * miden es OTRA cosa —el token, el rehidratado, el logging— y antes pasaban
 * porque llevaban `project_ids` por costumbre.
 *
 * Sin este default, esos tests fallan con `no_access` y el sintoma no nombra la
 * causa. Con el, el que quiere probar "sin acceso" lo dice explicitamente
 * (`area_access: []`), que es lo correcto: el caso interesante se declara, el
 * caso de fondo no.
 */
function mockMe(body: MeResponse, ok = true, status = 200): ReturnType<typeof vi.fn> {
  const withAccess: MeResponse = {
    area_access: [{ area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"] , is_own_area: false }],
    ...body,
  };
  const fetchMock = vi.fn().mockResolvedValue({
    ok,
    status,
    json: async () => withAccess,
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** Stubs global fetch to reject GET /me (network failure). */
function mockMeNetworkFailure(): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn().mockRejectedValue(new Error("network down"));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

// ---------------------------------------------------------------------------
// Shared store factory — each test gets a fresh isolated store
// ---------------------------------------------------------------------------

let store: StoreApi<AuthStore>;

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  vi.restoreAllMocks();
  store = createAuthStore();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

// ---------------------------------------------------------------------------
// Requirement: token-en-memoria-nunca-localStorage
// ---------------------------------------------------------------------------

describe("setSession — storage", () => {
  it("test_set_session_stores_in_session_storage_not_local_storage", async () => {
    mockMe(ME_ACTIVE);

    await store.getState().setSession(VALID_JWT);

    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBe(VALID_JWT);
    expect(localStorage.getItem("mobeats_kb.access_token")).toBeNull();
    expect(localStorage.length).toBe(0);
  });
});

describe("clear — storage cleanup", () => {
  it("test_clear_removes_token_from_session_storage", async () => {
    mockMe(ME_ACTIVE);
    await store.getState().setSession(VALID_JWT);
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBe(VALID_JWT);

    store.getState().clear();

    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBeNull();
    expect(store.getState().accessToken).toBeNull();
    expect(store.getState().status).toBe("anon");
  });
});

// ---------------------------------------------------------------------------
// Requirement: jwt-decodificado-a-claims (MODIFIED) — permissions come from GET /me,
// not the JWT payload.
// ---------------------------------------------------------------------------

describe("setSession — permissions resolved from GET /me, not the JWT payload", () => {
  it("test_set_session_populates_permissions_from_get_me_not_jwt_payload", async () => {
    // The JWT itself carries DIFFERENT org_id/project_ids/roles-shaped junk (which
    // setSession must never read) — proves the source really is GET /me.
    const jwtWithDecoyClaims = makeJwt({
      sub: "u-1",
      jti: "jti-xyz",
      exp: 9999999999,
      org_id: "decoy-org",
      roles_json: JSON.stringify({ "decoy-p": "org_admin" }),
    });
    mockMe(ME_ACTIVE);

    const result = await store.getState().setSession(jwtWithDecoyClaims);

    expect(result).toEqual({ ok: true });
    const { claims, status } = store.getState();
    expect(status).toBe("authed");
    expect(claims).toMatchObject({
      sub: "u-1",
      org_id: "org-1",
      jti: "jti-xyz",
      exp: 9999999999,
    });
  });

  it("accepts a token WITHOUT org_id or project_ids at all", async () => {
    const bareJwt = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });
    mockMe(ME_ACTIVE);

    const result = await store.getState().setSession(bareJwt);

    expect(result).toEqual({ ok: true });
    expect(store.getState().status).toBe("authed");
  });
});

// ---------------------------------------------------------------------------
// The 'resolving' state — token valid, GET /me in flight.
// ---------------------------------------------------------------------------

describe("setSession — 'resolving' state while GET /me is in flight", () => {
  it("stays 'resolving' (not 'no_access', not 'authed') while /me is pending, even for a token with no org_id/project_ids", async () => {
    // A pending fetch promise that never resolves during this test's lifetime —
    // lets us observe the state machine mid-flight.
    type MeFetchResponse = { ok: boolean; status: number; json: () => Promise<unknown> };
    let resolvePending!: (value: MeFetchResponse) => void;
    const pending = new Promise<MeFetchResponse>((resolve) => {
      resolvePending = resolve;
    });
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(pending));

    const bareJwt = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });
    const promise = store.getState().setSession(bareJwt);

    // Synchronously right after calling setSession (before awaiting it) — the
    // identity-decode half already ran (it's before the first `await`).
    expect(store.getState().status).toBe("resolving");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBe(bareJwt);

    resolvePending({ ok: true, status: 200, json: async () => ME_ACTIVE });
    await promise;
    expect(store.getState().status).toBe("authed");
  });
});

// ---------------------------------------------------------------------------
// A /me that resolves AFTER its session was cleared or replaced (4R RESILIENCE-001 /
// RELIABILITY-003). `setSession` awaits `/me`; whatever happened to the store meanwhile
// wins, and the late answer MUST NOT write `authed`, claims, or clear a newer session.
// ---------------------------------------------------------------------------

type MeFetchResponse = { ok: boolean; status: number; json: () => Promise<unknown> };

/** Stubs fetch so each GET /me call returns its own promise, settled by the test. */
function deferredMeCalls() {
  const calls: Array<{
    resolve: (value: MeFetchResponse) => void;
    reject: (reason: unknown) => void;
  }> = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      () =>
        new Promise<MeFetchResponse>((resolve, reject) => {
          calls.push({ resolve, reject });
        }),
    ),
  );
  const answer = (body: MeResponse): MeFetchResponse => ({
    ok: true,
    status: 200,
    json: async () => body,
  });
  return { calls, answer };
}

const OLDER_JWT = makeJwt({ sub: "u-1", jti: "jti-older", exp: 9999999999 });
const NEWER_JWT = makeJwt({ sub: "u-1", jti: "jti-newer", exp: 9999999999 });
const ME_OLDER: MeResponse = { ...ME_ACTIVE, org_id: "org-older" };
const ME_NEWER: MeResponse = { ...ME_ACTIVE, org_id: "org-newer" };

describe("setSession — a late /me never overrides what happened meanwhile", () => {
  it("test_set_session_cleared_while_me_is_pending_ends_anon", async () => {
    const { calls, answer } = deferredMeCalls();
    const pending = store.getState().setSession(VALID_JWT);
    expect(store.getState().status).toBe("resolving");

    store.getState().clear();
    calls[0]?.resolve(answer(ME_ACTIVE));

    expect(await pending).toEqual({ ok: false, reason: "superseded" });
    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBeNull();
    expect(sessionStorage.getItem(SESSION_STORAGE_KEY)).toBeNull();
  });

  it("test_set_session_superseded_by_a_newer_token_is_not_overwritten_by_the_older_me", async () => {
    const { calls, answer } = deferredMeCalls();
    const older = store.getState().setSession(OLDER_JWT);
    const newer = store.getState().setSession(NEWER_JWT);

    // The newer session settles first; the older /me answers afterwards.
    calls[1]?.resolve(answer(ME_NEWER));
    expect(await newer).toEqual({ ok: true });
    calls[0]?.resolve(answer(ME_OLDER));
    expect(await older).toEqual({ ok: false, reason: "superseded" });

    expect(store.getState().status).toBe("authed");
    expect(store.getState().accessToken).toBe(NEWER_JWT);
    expect(store.getState().claims?.org_id).toBe("org-newer");
    expect(store.getState().claims?.jti).toBe("jti-newer");
    expect(sessionStorage.getItem(SESSION_STORAGE_KEY)).toBe(NEWER_JWT);
  });

  it("an older /me answering FIRST does not settle the newer session, and an older /me failing does not clear it", async () => {
    const { calls, answer } = deferredMeCalls();
    const older = store.getState().setSession(OLDER_JWT);
    const newer = store.getState().setSession(NEWER_JWT);

    calls[0]?.reject(new Error("network down"));
    expect(await older).toEqual({ ok: false, reason: "superseded" });
    // Still the newer session, still waiting for ITS /me.
    expect(store.getState().status).toBe("resolving");
    expect(store.getState().accessToken).toBe(NEWER_JWT);
    expect(sessionStorage.getItem(SESSION_STORAGE_KEY)).toBe(NEWER_JWT);

    calls[1]?.resolve(answer(ME_NEWER));
    expect(await newer).toEqual({ ok: true });
    expect(store.getState().claims?.org_id).toBe("org-newer");
  });

  it("an older /me resolving to no_access does not clear the newer session", async () => {
    const { calls, answer } = deferredMeCalls();
    const older = store.getState().setSession(OLDER_JWT);
    const newer = store.getState().setSession(NEWER_JWT);

    calls[0]?.resolve(answer({ ...ME_OLDER, status: "inactive" }));
    expect(await older).toEqual({ ok: false, reason: "superseded" });
    expect(store.getState().accessToken).toBe(NEWER_JWT);

    calls[1]?.resolve(answer(ME_NEWER));
    expect(await newer).toEqual({ ok: true });
    expect(store.getState().status).toBe("authed");
  });
});

// ---------------------------------------------------------------------------
// no_access — two distinguishable causes.
// ---------------------------------------------------------------------------

describe("setSession — GET /me resolves no_access", () => {
  it("test_set_session_no_access_when_status_is_inactive", async () => {
    mockMe({ org_id: "org-1", status: "inactive", area_access: [{ area_id: "a-1", area_name: "T", sensitivities: ["restringido"] , is_own_area: false }] });

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "no_access", cause: "inactive_status" });
    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBeNull();
  });

  it("test_set_session_no_access_when_no_axis_grants_anything", async () => {
    // PR2b: ya no hay eje viejo que consultar. Sin `area_access` y sin ser
    // Admin, es el UNICO estado que significa "sin acceso" — y ahora es el
    // unico que existe, en vez de uno de tres.
    mockMe({ org_id: "org-1", status: "active", area_access: [] });

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "no_access", cause: "no_access_grants" });
    expect(store.getState().status).toBe("anon");
  });
});

// ---------------------------------------------------------------------------
// El gate de acceso mira los DOS ejes y el sujeto Admin (RISK-001 / C1).
//
// El PR que vacio el grant por default del self-service dejo a todo usuario
// auto-aprovisionado con `project_ids: []`. Con un gate que solo miraba ese eje,
// asignarle Area y Nivel —el UNICO remedio que el modelo nuevo ofrece— no lo
// desbloqueaba: el frontend borraba la sesion y rebotaba a
// `/login?error=no_project_access` para siempre.
// ---------------------------------------------------------------------------

describe("setSession — que significa 'tiene acceso' para cada tipo de sujeto", () => {
  it("test_set_session_admits_an_admin_without_areas_or_projects", async () => {
    // El arranque en frio: `bootstrap_admin` marca `is_admin` y el Admin existe
    // ANTES de que exista cualquier configuracion de accesos. Exigirle
    // `area_access` no vacio dejaria afuera a la unica persona que puede
    // otorgarselo a los demas.
    mockMe({
      org_id: "org-1",
      status: "active",
      is_admin: true,
      level: null,
      area_access: [],
    });

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: true });
    expect(store.getState().status).toBe("authed");
  });

  it("test_set_session_admits_a_level_subject_with_area_access_and_no_projects", async () => {
    // El remedio que el modelo nuevo SI ofrece: un Admin le asigna Area y Nivel.
    // Sin esta rama el remedio no existe y el usuario queda fuera para siempre.
    mockMe({
      org_id: "org-1",
      status: "active",
      is_admin: false,
      level: { area_id: "a-1", area_name: "Marketing", level_number: 2, alias: null },
      area_access: [{ area_id: "a-1", area_name: "Marketing", sensitivities: ["restringido"] , is_own_area: false }],
    });

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: true });
    expect(store.getState().status).toBe("authed");
  });

  // PR6-C (Home V2): `claims.area_access` did not exist until this unit — `/me`'s
  // `area_access` was read LOCALLY by the session gate above and then discarded,
  // never copied onto `Claims`. `HomeClient`'s "General + one card per área" needs
  // exactly this set (`frontend-home §home-cards-son-general-y-una-por-area`), and
  // `is_own_area` MUST survive the copy — it is what the "Tu área" badge reads.
  it("test_set_session_carries_area_access_onto_claims_including_is_own_area", async () => {
    mockMe({
      org_id: "org-1",
      status: "active",
      is_admin: false,
      level: { area_id: "a-1", area_name: "Marketing", level_number: 2, alias: null },
      area_access: [
        { area_id: "a-1", area_name: "Marketing", sensitivities: ["restringido"], is_own_area: true },
        { area_id: "a-2", area_name: "Tecnología", sensitivities: ["publico_interno"], is_own_area: false },
      ],
    });

    await store.getState().setSession(VALID_JWT);

    expect(store.getState().claims?.area_access).toEqual([
      { area_id: "a-1", area_name: "Marketing", sensitivities: ["restringido"], is_own_area: true },
      { area_id: "a-2", area_name: "Tecnología", sensitivities: ["publico_interno"], is_own_area: false },
    ]);
  });

  it("test_set_session_denies_a_member_without_area_access", async () => {
    // INVERTIDO en PR2b (2b.5), y la inversion es el punto de la unidad.
    //
    // Este test se llamaba `test_set_session_still_admits_a_legacy_role_grants_user_without_area_access`
    // y aseveraba lo CONTRARIO: que un usuario con `project_ids` no vacio y sin
    // `area_access` entraba igual. Ese disyunto era deuda con fecha —existia
    // para que nadie perdiera el login al mergearse PR2a— y la fecha era esta
    // unidad: con `role_grants` dropeada, `project_ids` dejo de poblarse y de
    // viajar en `/me`.
    //
    // Asi que la propiedad se invierte a proposito: un Miembro sin `area_access`
    // y que no es Admin NO tiene acceso, y la sesion se limpia con la causa que
    // dice cual es la accion de operador que lo arregla (un Admin le asigna Area
    // y Nivel). Dejar el test viejo verde habria requerido conservar un eje
    // muerto decidiendo el login.
    mockMe({
      org_id: "org-1",
      status: "active",
      is_admin: false,
      level: null,
      area_access: [],
    });

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({
      ok: false,
      reason: "no_access",
      cause: "no_access_grants",
    });
    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
  });

  it("test_set_session_denies_an_inactive_admin", async () => {
    // `is_admin` no es un pase libre sobre el ciclo de vida de la cuenta: una
    // cuenta desactivada esta desactivada aunque el sujeto sea Admin.
    mockMe({
      org_id: "org-1",
      status: "inactive",
      is_admin: true,
      level: null,
      area_access: [],
    });

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "no_access", cause: "inactive_status" });
    expect(store.getState().status).toBe("anon");
  });
});

// ---------------------------------------------------------------------------
// GET /me failing — MUST fail closed, never leave the user 'authed'.
// ---------------------------------------------------------------------------

describe("setSession — GET /me failing", () => {
  it("test_set_session_clears_store_when_get_me_fails: network error", async () => {
    mockMeNetworkFailure();

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "me_request_failed" });
    expect(store.getState().status).not.toBe("authed");
    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBeNull();
  });

  it("test_set_session_clears_store_when_get_me_fails: HTTP 401", async () => {
    mockMe(ME_ACTIVE, false, 401);

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "me_request_failed" });
    expect(store.getState().status).toBe("anon");
  });

  it("test_set_session_clears_store_when_get_me_fails: HTTP 403", async () => {
    mockMe(ME_ACTIVE, false, 403);

    const result = await store.getState().setSession(VALID_JWT);

    expect(result).toEqual({ ok: false, reason: "me_request_failed" });
    expect(store.getState().status).toBe("anon");
  });

  it("never leaves claims populated with an empty/stale shape (no fail-open)", async () => {
    mockMeNetworkFailure();

    await store.getState().setSession(VALID_JWT);

    // Fail-closed means null claims, NOT `{ org_id: '', project_ids: [], roles: {} }` —
    // a caller must be unable to distinguish "resolved to nothing" from "unauthenticated".
    expect(store.getState().claims).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Requirement: setSession MUST report WHY it rejected a token BEFORE ever calling
// GET /me — an unusable token never reaches the network.
// ---------------------------------------------------------------------------

describe("setSession — token-shape rejections never call GET /me", () => {
  it("reports an undecodable token as malformed without calling fetch", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);

    const result = await store.getState().setSession("not-a-jwt");

    expect(result).toEqual({ ok: false, reason: "malformed_token" });
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("anon");
  });

  it("reports missing sub/jti/exp as missing_claims without calling fetch", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const noIdentityJwt = makeJwt({});

    const result = await store.getState().setSession(noIdentityJwt);

    expect(result).toEqual({
      ok: false,
      reason: "missing_claims",
      missing: ["sub", "jti", "exp"],
    });
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("reports a single missing identity claim", async () => {
    const jwt = makeJwt({ sub: "u-1", exp: 9999999999 }); // jti absent

    const result = await store.getState().setSession(jwt);

    expect(result).toEqual({ ok: false, reason: "missing_claims", missing: ["jti"] });
  });

  it("rejects an already-expired token without calling fetch", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const expiredJwt = makeJwt({ sub: "u-1", jti: "jti-exp", exp: 1 });

    const result = await store.getState().setSession(expiredJwt);

    expect(result).toEqual({ ok: false, reason: "expired" });
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBeNull();
    expect(sessionStorage.getItem("mobeats_kb.access_token")).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// GET /me hanging — 'resolving' must be BOUNDED (RESI-003).
//
// `fetchMe` used a bare `fetch` with no AbortController and no timeout. A backend
// that accepts the connection and never answers left the promise pending forever:
// the store stayed in 'resolving' and `AuthGuard`, which treats 'resolving' like
// 'authenticating', showed a spinner with no bound and no retry. Nothing in the
// stack imposed a ceiling — jsdom, the browser and `fetch` all wait indefinitely.
//
// Fake timers, not real ones: a test that waits out a real timeout either takes
// the timeout's length or asserts against a shortened value that is not the one
// shipping.
// ---------------------------------------------------------------------------

/** Stubs fetch with a request that NEVER answers but does honour `signal`. */
function mockMeHangs(): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(
    (_url: string, init?: RequestInit) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          reject(new DOMException("The operation was aborted.", "AbortError"));
        });
      })
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock as unknown as ReturnType<typeof vi.fn>;
}

describe("setSession — GET /me hanging is bounded by a timeout", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("aborts a hung GET /me and fails closed instead of pending forever", async () => {
    vi.useFakeTimers();
    mockMeHangs();

    const promise = store.getState().setSession(VALID_JWT);
    expect(store.getState().status).toBe("resolving");

    // Nothing has timed out yet — the ceiling must not fire early either.
    await vi.advanceTimersByTimeAsync(ME_REQUEST_TIMEOUT_MS - 1);
    expect(store.getState().status).toBe("resolving");

    await vi.advanceTimersByTimeAsync(2);
    const result = await promise;

    // A timeout is handled as the /me failure it is — the SAME fail-closed path as
    // a 401 or a network error, never an optimistic 'authed'.
    expect(result).toEqual({ ok: false, reason: "me_request_failed" });
    expect(store.getState().status).toBe("anon");
    expect(store.getState().claims).toBeNull();
    expect(store.getState().accessToken).toBeNull();
    expect(sessionStorage.getItem(SESSION_STORAGE_KEY)).toBeNull();
  });

  it("passes an AbortSignal to fetch", async () => {
    vi.useFakeTimers();
    const fetchMock = mockMeHangs();

    const promise = store.getState().setSession(VALID_JWT);
    await vi.advanceTimersByTimeAsync(ME_REQUEST_TIMEOUT_MS + 1);
    await promise;

    const init = fetchMock.mock.calls[0]?.[1] as RequestInit | undefined;
    expect(init?.signal).toBeInstanceOf(AbortSignal);
  });

  it("does not abort a request that already succeeded", async () => {
    // The timer must be CLEARED on the happy path. Without that, a session that
    // resolved fine would be torn down when the stale timeout fired later — a
    // logout with no cause, minutes after login.
    vi.useFakeTimers();
    mockMe(ME_ACTIVE);

    await store.getState().setSession(VALID_JWT);
    expect(store.getState().status).toBe("authed");

    await vi.advanceTimersByTimeAsync(ME_REQUEST_TIMEOUT_MS * 3);

    expect(store.getState().status).toBe("authed");
    expect(store.getState().claims).not.toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Requirement: OIDC ID token carries email + name (scope includes 'email profile').
// ---------------------------------------------------------------------------

describe("setSession — email and name extraction from the OIDC ID token", () => {
  it("test_set_session_populates_email_and_name_when_present", async () => {
    mockMe(ME_ACTIVE);
    const jwt = makeJwt({
      sub: "u-1",
      jti: "jti-xyz",
      exp: 9999999999,
      email: "ana@tekiio.com",
      name: "Ana García",
    });

    await store.getState().setSession(jwt);

    const { claims } = store.getState();
    expect(claims!.email).toBe("ana@tekiio.com");
    expect(claims!.name).toBe("Ana García");
    expect(claims!.sub).toBe("u-1");
    expect(store.getState().status).toBe("authed");
  });

  it("test_set_session_leaves_email_and_name_undefined_when_absent", async () => {
    mockMe(ME_ACTIVE);

    await store.getState().setSession(VALID_JWT);

    const { claims } = store.getState();
    expect(claims!.email).toBeUndefined();
    expect(claims!.name).toBeUndefined();
    expect(store.getState().status).toBe("authed");
  });
});

// ---------------------------------------------------------------------------
// Requirement: the eager rehydration at module load must not fail mute either.
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// google-idp-and-backend-session: `email` for DISPLAY comes from GET /me.
//
// The session token the backend signs carries iss/aud/sub/jti/iat/exp and NO
// `email` (design D4), and its `sub` is `users.id` — an internal UUID. While
// `claims.email` was token-only, `getDisplayName(name, email, sub)` fell all the
// way through to `sub` and the UI greeted the person with that UUID. Measured in
// dev on 2026-08-28: "¡Hola, 0c99af28-e957-4239-aad1-ce978e878abf!".
//
// These tests pin the SOURCE and its PRECEDENCE, which is where the regression
// lived — not the derivation, which `displayName.test.ts` already covers.
// ---------------------------------------------------------------------------

describe("setSession — email for display", () => {
  it("takes email from GET /me when the session token carries none", async () => {
    mockMe({ ...ME_ACTIVE, email: "base.conocimiento@tekiio.com.ar" });

    // VALID_JWT deliberately has no `email` claim — like the real session token.
    await store.getState().setSession(VALID_JWT);

    expect(store.getState().claims?.email).toBe("base.conocimiento@tekiio.com.ar");
  });

  it("prefers GET /me over the token's own email claim", async () => {
    // The database row is authoritative for identity; a token claim can be stale
    // (an admin changed the address after the token was issued).
    const tokenWithEmail = makeJwt({
      sub: "u-1",
      jti: "jti-xyz",
      exp: 9999999999,
      email: "stale@old.example",
    });
    mockMe({ ...ME_ACTIVE, email: "fresh@tekiio.com.ar" });

    await store.getState().setSession(tokenWithEmail);

    expect(store.getState().claims?.email).toBe("fresh@tekiio.com.ar");
  });

  it("falls back to the token's email when /me omits it", async () => {
    // A new frontend against an api that predates this change, and IdP-token mode
    // (local Keycloak), where the id_token does carry `email`.
    const tokenWithEmail = makeJwt({
      sub: "u-1",
      jti: "jti-xyz",
      exp: 9999999999,
      email: "from.token@tekiio.com.ar",
    });
    mockMe(ME_ACTIVE);

    await store.getState().setSession(tokenWithEmail);

    expect(store.getState().claims?.email).toBe("from.token@tekiio.com.ar");
  });

  it("leaves email ABSENT rather than empty when neither source has a value", async () => {
    // Truthiness, not presence — same finding as displayName.ts's Lote 15. An
    // empty string here would make getDisplayName render "¡Hola, !" instead of
    // falling through to the next priority.
    mockMe({ ...ME_ACTIVE, email: "" });

    await store.getState().setSession(VALID_JWT);

    expect(store.getState().claims?.email).toBeUndefined();
  });
});


// ---------------------------------------------------------------------------
// self-service-tekiio-provisioning (piece 2): `name` for DISPLAY comes from
// GET /me's `display_name`.
//
// Without this, piece 2 shipped with ZERO user-visible effect. The backend work
// was done — an additive column GRANT, `display_name` threaded through
// `ResolvedIdentity` and 8 construction sites, into `GET /me` — and the greeting
// still rendered the email's local part, because `getDisplayName(name, email, sub)`
// only ever saw `name` from the token, which Google's session token does not carry.
// The 90% that was hard, without the 10% that produces the outcome.
//
// Same merge point and same precedence rule as `email`: the `users` row is the
// authority on identity, the token claim is the fallback.
// ---------------------------------------------------------------------------

describe("setSession — name for display", () => {
  it("takes name from GET /me's display_name when the session token carries none", async () => {
    mockMe({ ...ME_ACTIVE, display_name: "Base de Conocimiento" });

    // VALID_JWT has no `name` claim — like the real session token.
    await store.getState().setSession(VALID_JWT);

    expect(store.getState().claims?.name).toBe("Base de Conocimiento");
  });

  it("prefers GET /me's display_name over the token's own name claim", async () => {
    // The row is authoritative: an admin may have corrected the name after the
    // token was minted.
    const tokenWithName = makeJwt({
      sub: "u-1",
      jti: "jti-xyz",
      exp: 9999999999,
      name: "Nombre Viejo",
    });
    mockMe({ ...ME_ACTIVE, display_name: "Nombre Nuevo" });

    await store.getState().setSession(tokenWithName);

    expect(store.getState().claims?.name).toBe("Nombre Nuevo");
  });

  it("falls back to the token's name when /me omits display_name", async () => {
    // IdP-token mode (local Keycloak), and a new frontend against an api that
    // predates `MeResponse.display_name`.
    const tokenWithName = makeJwt({
      sub: "u-1",
      jti: "jti-xyz",
      exp: 9999999999,
      name: "Del Token",
    });
    mockMe(ME_ACTIVE);

    await store.getState().setSession(tokenWithName);

    expect(store.getState().claims?.name).toBe("Del Token");
  });

  it("leaves name ABSENT rather than empty when neither source has a value", async () => {
    // Truthiness, not presence — displayName.ts's Lote 15 finding. An empty
    // `name` here would make getDisplayName render "¡Hola, !" instead of falling
    // through to the email's local part.
    mockMe({ ...ME_ACTIVE, display_name: "" });

    await store.getState().setSession(VALID_JWT);

    expect(store.getState().claims?.name).toBeUndefined();
  });
});

describe("rehydrateFromSessionStorage", () => {
  it("authenticates from a valid stored token", async () => {
    mockMe(ME_ACTIVE);
    const { rehydrateFromSessionStorage, SESSION_STORAGE_KEY } = await import(
      "@/stores/authStore"
    );
    sessionStorage.setItem(SESSION_STORAGE_KEY, VALID_JWT);

    const result = await rehydrateFromSessionStorage(store);

    expect(result).toEqual({ ok: true });
    expect(store.getState().status).toBe("authed");
  });

  it("logs the reason when the stored token is refused (expired)", async () => {
    const { rehydrateFromSessionStorage, SESSION_STORAGE_KEY } = await import(
      "@/stores/authStore"
    );
    sessionStorage.setItem(
      SESSION_STORAGE_KEY,
      makeJwt({ sub: "u-1", jti: "jti-exp", exp: 1 })
    );
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const result = await rehydrateFromSessionStorage(store);

    expect(result).toEqual({ ok: false, reason: "expired" });
    expect(errorSpy).toHaveBeenCalled();
    expect(errorSpy.mock.calls.flat().join(" ")).toContain("expired");
  });

  it("logs the cause when the stored token resolves no_access", async () => {
    mockMe({ org_id: "org-1", status: "inactive" });
    const { rehydrateFromSessionStorage, SESSION_STORAGE_KEY } = await import(
      "@/stores/authStore"
    );
    sessionStorage.setItem(SESSION_STORAGE_KEY, VALID_JWT);
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const result = await rehydrateFromSessionStorage(store);

    expect(result).toEqual({ ok: false, reason: "no_access", cause: "inactive_status" });
    expect(errorSpy.mock.calls.flat().join(" ")).toContain("inactive_status");
  });

  it("does nothing and stays silent when there is no stored token", async () => {
    const { rehydrateFromSessionStorage } = await import("@/stores/authStore");
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const result = await rehydrateFromSessionStorage(store);

    expect(result).toBeNull();
    expect(errorSpy).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("anon");
  });
});

// ---------------------------------------------------------------------------
// token-en-memoria-nunca-localStorage — the REHYDRATION path
//
// These cover what `test_set_session_stores_in_session_storage_not_local_storage`
// above does NOT: the exported `rehydrateFromSessionStorage` entry point, and the
// no-op-when-empty property. The retired
// `test_auth_provider_rehydrates_from_session_storage_not_local_storage` simulated
// the storage read inline; this calls the real function, so a change to how
// rehydration reads storage is covered instead of duplicated in the test.
//
// Why the invariant is worth two entry points: `lib/auth/oidc.ts` overrides BOTH
// oidc-client-ts stores to sessionStorage, `stateStore` included — it defaults to
// localStorage in v3 and holds the PKCE verifier (AD-B6-2, XSS vector). A leak can
// therefore come from setSession OR from the module-load rehydration.
//
// `tests/e2e/token-storage.spec.ts` asserts the same thing more strongly, reading
// real localStorage keys in a real browser — but the Playwright suite is NOT wired
// into CI (`.gitlab/ci/test.yml` has no playwright job), so it does not run on a
// pipeline. Unit coverage here is what actually gates every commit.
// ---------------------------------------------------------------------------

describe("authStore — rehydration never touches localStorage", () => {
  it("test_rehydrates_from_session_storage_and_never_writes_local_storage", async () => {
    mockMe(ME_ACTIVE);
    sessionStorage.setItem(SESSION_STORAGE_KEY, VALID_JWT);

    const result = await rehydrateFromSessionStorage(store);

    expect(result?.ok).toBe(true);
    expect(store.getState().accessToken).toBe(VALID_JWT);
    expect(store.getState().status).toBe("authed");

    // The guard: nothing reached localStorage, under any key.
    expect(localStorage.length).toBe(0);
    expect(localStorage.getItem(SESSION_STORAGE_KEY)).toBeNull();
  });

  it("test_rehydration_is_a_noop_when_session_storage_is_empty", async () => {
    const fetchMock = mockMe(ME_ACTIVE);

    const result = await rehydrateFromSessionStorage(store);

    // No stored token -> null, and NO request: rehydration must not probe the
    // backend for a session that was never there.
    expect(result).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("anon");
    expect(localStorage.length).toBe(0);
  });
});

// ---------------------------------------------------------------------------
// edit-user-display-name: el nombre de la sesión, sin tocar la autenticación
// (frontend-app-shell §el-modal-de-usuario-edita-el-nombre-con-su-propio-guardado)
// ---------------------------------------------------------------------------

describe("setSessionName — sólo el nombre", () => {
  it("test_set_session_name_changes_only_the_name_and_never_the_auth_status", async () => {
    const fetchMock = mockMe({ ...ME_ACTIVE, display_name: "Ana Viejo" });
    await store.getState().setSession(VALID_JWT);
    const before = store.getState();
    expect(before.status).toBe("authed");
    expect(before.claims?.name).toBe("Ana Viejo");
    fetchMock.mockClear();

    const statuses: string[] = [];
    const unsubscribe = store.subscribe((state) => statuses.push(state.status));
    store.getState().setSessionName("Ana María");
    unsubscribe();

    const after = store.getState();
    // Cambia `claims.name` y NADA más: ni el token, ni el resto de `claims`.
    expect(after.claims).toEqual({ ...before.claims, name: "Ana María" });
    expect(after.accessToken).toBe(before.accessToken);
    expect(sessionStorage.getItem(SESSION_STORAGE_KEY)).toBe(VALID_JWT);
    // Una sola actualización, y en `authed`: nunca pasa por `resolving` (que
    // desmontaría el shell) ni por `anon`.
    expect(statuses).toEqual(["authed"]);
    expect(after.status).toBe("authed");
    // Sin red: el nombre viene de la respuesta del PUT, no de releer /me.
    expect(fetchMock).not.toHaveBeenCalled();

    // Sin sesión no hay nombre que fijar: la acción no hace nada.
    const anon = createAuthStore();
    anon.getState().setSessionName("Nadie");
    expect(anon.getState().claims).toBeNull();
    expect(anon.getState().status).toBe("anon");
  });
});
