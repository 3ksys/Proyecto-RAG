/**
 * sessionHandoff.test.ts — tests for lib/auth/sessionHandoff.ts
 *
 * Spec (frontend-auth delta, sesion-multipestana-y-proyectos-admin):
 * - la-sesion-se-entrega-entre-pestanas-del-mismo-origen (ADDED)
 * - token-en-memoria-nunca-localStorage (MODIFIED): a handed-off token enters only via
 *   `setSession`, so it lands in THIS tab's sessionStorage and never in localStorage.
 *
 * The handoff is exercised through an in-memory fake bus that behaves like
 * `BroadcastChannel` in the two ways that matter: a message is delivered to every OTHER
 * open channel of the same name (never back to its sender), and delivery is
 * asynchronous (a queued microtask, not a synchronous call inside `postMessage`).
 * Each "tab" is its own `createAuthStore()`; they share jsdom's single sessionStorage,
 * which is harmless here because only the requesting tab ever reads it.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { readFileSync } from "fs";
import { join, relative } from "path";
import type { StoreApi } from "zustand";
import {
  HANDOFF_CHANNEL_NAME,
  HANDOFF_EXCLUDED_PATHS,
  HANDOFF_WAIT_MS,
  OFFER_MIN_REMAINING_MS,
  broadcastLogout,
  createNonce,
  parseSessionMessage,
  startSessionHandoff,
  type SessionHandoffDeps,
} from "@/lib/auth/sessionHandoff";
import { authStore, createAuthStore, SESSION_STORAGE_KEY, type AuthStore } from "@/stores/authStore";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import { ROOT, collectTsxFiles } from "@/tests/unit/helpers/tsxScan";
import type { MeResponse } from "@/types/api";

const VALID_NONCE = "0f8a7c1e-3b2d-4e5f-9a6b-7c8d9e0f1a2b";
const B_NONCE = "b0000000-0000-4000-8000-000000000001";
const VALID_TOKEN = makeJwt({ sub: "u-1", jti: "jti-1", exp: 9999999999 });
const A_TOKEN = makeJwt({ sub: "u-1", jti: "jti-a", exp: 9999999999 });
const OTHER_TOKEN = makeJwt({ sub: "u-1", jti: "jti-other", exp: 9999999999 });

const ME_ACTIVE: MeResponse = {
  org_id: "org-1",
  status: "active",
  area_access: [
    { area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"], is_own_area: false },
  ],
};

// ---------------------------------------------------------------------------
// Fake BroadcastChannel bus
// ---------------------------------------------------------------------------

interface FakeChannel {
  name: string;
  closed: boolean;
  onMessage: (data: unknown) => void;
  postMessage: ReturnType<typeof vi.fn<(message: unknown) => void>>;
  close: ReturnType<typeof vi.fn<() => void>>;
}

function createFakeBus() {
  const open = new Set<FakeChannel>();
  const created: FakeChannel[] = [];

  const createChannel = vi.fn((name: string, onMessage: (data: unknown) => void) => {
    const channel: FakeChannel = {
      name,
      closed: false,
      onMessage,
      postMessage: vi.fn((message: unknown) => {
        if (channel.closed) throw new Error("InvalidStateError: posted on a closed channel");
        const copy: unknown = structuredClone(message);
        for (const other of Array.from(open)) {
          if (other === channel || other.name !== name) continue;
          queueMicrotask(() => {
            if (!other.closed) other.onMessage(copy);
          });
        }
      }),
      close: vi.fn(() => {
        channel.closed = true;
        open.delete(channel);
      }),
    };
    open.add(channel);
    created.push(channel);
    return channel;
  });

  /** A raw participant: posts arbitrary payloads and records what it receives. */
  function probe() {
    const received: unknown[] = [];
    const channel = createChannel(HANDOFF_CHANNEL_NAME, (data) => received.push(data));
    return { post: (message: unknown) => channel.postMessage(message), received, channel };
  }

  /** A scripted "authenticated tab": answers every request with an offer of `token`. */
  function answerer(token: string) {
    const channel = createChannel(HANDOFF_CHANNEL_NAME, (data) => {
      const message = data as { type?: string; nonce?: string };
      if (message.type === "session-request") {
        channel.postMessage({ v: 1, type: "session-offer", nonce: message.nonce, token });
      }
    });
    return channel;
  }

  return { createChannel, created, probe, answerer };
}

/** Lets queued bus deliveries and the promise chains they start run, without moving time. */
async function flush(): Promise<void> {
  await vi.advanceTimersByTimeAsync(0);
}

// ---------------------------------------------------------------------------
// Tabs
// ---------------------------------------------------------------------------

const NOW = 1_700_000_000_000;

function authedStore(expSeconds: number, token = A_TOKEN): StoreApi<AuthStore> {
  const store = createAuthStore();
  store.setState({
    accessToken: token,
    status: "authed",
    claims: { sub: "u-1", org_id: "org-1", jti: "jti-a", exp: expSeconds },
  });
  return store;
}

const stops: Array<() => void> = [];

function startTab(
  bus: ReturnType<typeof createFakeBus>,
  store: StoreApi<AuthStore>,
  overrides: Partial<SessionHandoffDeps> = {},
): () => void {
  const stop = startSessionHandoff({
    store,
    createChannel: bus.createChannel,
    pathname: () => "/chat",
    now: () => Date.now(),
    ...overrides,
  });
  stops.push(stop);
  return stop;
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
  sessionStorage.clear();
  localStorage.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ME_ACTIVE }),
  );
});

afterEach(() => {
  while (stops.length > 0) stops.pop()?.();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

/**
 * Every shape `parseSessionMessage` MUST refuse. Each row is one way a message from a
 * foreign script, an older/newer bundle, or a corrupted payload can differ from the
 * three accepted forms.
 */
const MALFORMED: ReadonlyArray<readonly [string, unknown]> = [
  ["null", null],
  ["a string", "session-request"],
  ["a number", 1],
  ["an array", [{ v: 1, type: "logout" }]],
  ["missing v", { type: "logout" }],
  ["v as a string", { v: "1", type: "logout" }],
  ["a future version", { v: 2, type: "logout" }],
  ["an unknown type", { v: 1, type: "session-steal", nonce: VALID_NONCE }],
  ["a request without nonce", { v: 1, type: "session-request" }],
  ["a nonce that is too short", { v: 1, type: "session-request", nonce: "abc-123" }],
  ["a nonce that is too long", { v: 1, type: "session-request", nonce: "a".repeat(65) }],
  ["a nonce with forbidden characters", { v: 1, type: "session-request", nonce: "0f8a7c1e_3b2d.4e5f9a6b" }],
  ["a non-string nonce", { v: 1, type: "session-request", nonce: 1234567890123456 }],
  ["an offer without token", { v: 1, type: "session-offer", nonce: VALID_NONCE }],
  ["an offer without nonce", { v: 1, type: "session-offer", token: VALID_TOKEN }],
  ["a token with two segments", { v: 1, type: "session-offer", nonce: VALID_NONCE, token: "aaa.bbb" }],
  ["a token with four segments", { v: 1, type: "session-offer", nonce: VALID_NONCE, token: "a.b.c.d" }],
  ["a token with an empty segment", { v: 1, type: "session-offer", nonce: VALID_NONCE, token: "a..c" }],
  ["a token outside base64url", { v: 1, type: "session-offer", nonce: VALID_NONCE, token: "a+b.c/d.e=f" }],
  ["a token over 8192 characters", { v: 1, type: "session-offer", nonce: VALID_NONCE, token: `${"a".repeat(8190)}.b.c` }],
  ["a non-string token", { v: 1, type: "session-offer", nonce: VALID_NONCE, token: 42 }],
];

/** The same malformed table, re-aimed at the pending nonce so only the shape is wrong. */
function malformedOffersFor(nonce: string): unknown[] {
  return [
    { v: 2, type: "session-offer", nonce, token: VALID_TOKEN },
    { type: "session-offer", nonce, token: VALID_TOKEN },
    { v: 1, type: "session-offer", nonce },
    { v: 1, type: "session-offer", nonce, token: "aaa.bbb" },
    { v: 1, type: "session-offer", nonce, token: `${"a".repeat(8190)}.b.c` },
    { v: 1, type: "session-offer", nonce, token: 42 },
    { v: 1, type: "session-offer", nonce: nonce.toUpperCase(), token: VALID_TOKEN },
    [{ v: 1, type: "session-offer", nonce, token: VALID_TOKEN }],
    JSON.stringify({ v: 1, type: "session-offer", nonce, token: VALID_TOKEN }),
  ];
}

describe("messages", () => {
  it("test_handoff_ignores_foreign_late_and_malformed_messages", async () => {
    for (const [label, message] of MALFORMED) {
      expect(parseSessionMessage(message), label).toBeNull();
    }

    // Anti-vacuity: the same validator accepts each of the three real forms, so the
    // nulls above are refusals and not a parser that refuses everything.
    expect(parseSessionMessage({ v: 1, type: "session-request", nonce: VALID_NONCE })).toEqual({
      v: 1,
      type: "session-request",
      nonce: VALID_NONCE,
    });
    expect(
      parseSessionMessage({ v: 1, type: "session-offer", nonce: VALID_NONCE, token: VALID_TOKEN }),
    ).toEqual({ v: 1, type: "session-offer", nonce: VALID_NONCE, token: VALID_TOKEN });
    expect(parseSessionMessage({ v: 1, type: "logout" })).toEqual({ v: 1, type: "logout" });
    // The 8192 bound is inclusive.
    const atTheLimit = `${"a".repeat(8188)}.b.c`;
    expect(atTheLimit).toHaveLength(8192);
    expect(
      parseSessionMessage({ v: 1, type: "session-offer", nonce: VALID_NONCE, token: atTheLimit }),
    ).not.toBeNull();

    // Through the bus: a pending request ignores a foreign nonce and every malformed
    // offer aimed at its own nonce, adopts the matching one, then ignores a late one.
    const bus = createFakeBus();
    const store = createAuthStore();
    const setSession = vi.spyOn(store.getState(), "setSession");
    startTab(bus, store, { createNonce: () => B_NONCE });
    const other = bus.probe();

    other.post({ v: 1, type: "session-offer", nonce: VALID_NONCE, token: OTHER_TOKEN });
    for (const offer of malformedOffersFor(B_NONCE)) other.post(offer);
    await flush();
    expect(setSession).not.toHaveBeenCalled();
    expect(store.getState().status).toBe("authenticating");

    other.post({ v: 1, type: "session-offer", nonce: B_NONCE, token: A_TOKEN });
    await flush();
    other.post({ v: 1, type: "session-offer", nonce: B_NONCE, token: OTHER_TOKEN });
    await flush();

    expect(setSession).toHaveBeenCalledOnce();
    expect(setSession).toHaveBeenCalledWith(A_TOKEN);
    expect(store.getState().accessToken).toBe(A_TOKEN);
  });
});

describe("createNonce and the protocol constants", () => {
  it("uses randomUUID and falls back to 16 random bytes in hex, both accepted by the parser", () => {
    const fromUuid = createNonce({
      randomUUID: () => "11111111-2222-4333-8444-555555555555",
      getRandomValues: () => {
        throw new Error("must not fall back when randomUUID exists");
      },
    });
    expect(fromUuid).toBe("11111111-2222-4333-8444-555555555555");

    const fromBytes = createNonce({
      getRandomValues: <T extends ArrayBufferView | null>(array: T): T => {
        (array as unknown as Uint8Array).set(Array.from({ length: 16 }, (_, i) => i * 17));
        return array;
      },
    });
    expect(fromBytes).toBe("00112233445566778899aabbccddeeff");

    // The real runtime source produces a nonce the protocol accepts.
    for (const nonce of [fromUuid, fromBytes, createNonce()]) {
      expect(parseSessionMessage({ v: 1, type: "session-request", nonce })).not.toBeNull();
    }
  });

  it("fixes the wait, the responder margin and every app/(auth) route", () => {
    expect(HANDOFF_WAIT_MS).toBe(400);
    expect(OFFER_MIN_REMAINING_MS).toBe(60_000);
    expect([...HANDOFF_EXCLUDED_PATHS].sort()).toEqual(["/auth/callback", "/login", "/logout"]);
  });
});

// ---------------------------------------------------------------------------
// The requesting tab
// ---------------------------------------------------------------------------

describe("requesting tab", () => {
  it("test_handoff_adopts_the_first_offer_matching_the_pending_nonce", async () => {
    const bus = createFakeBus();
    // Two tabs both answer: the first offer wins, the second is late by construction.
    bus.answerer(A_TOKEN);
    bus.answerer(OTHER_TOKEN);

    const b = createAuthStore();
    const setSession = vi.spyOn(b.getState(), "setSession");
    startTab(bus, b, { createNonce: () => B_NONCE });

    expect(b.getState().status).toBe("authenticating");
    const requestChannel = bus.created[2];
    expect(requestChannel.postMessage).toHaveBeenCalledWith({
      v: 1,
      type: "session-request",
      nonce: B_NONCE,
    });

    await flush();

    expect(setSession).toHaveBeenCalledOnce();
    expect(setSession).toHaveBeenCalledWith(A_TOKEN);
    expect(b.getState().status).toBe("authed");

    // The timer was cancelled on adoption: running past the wait changes nothing.
    const clear = vi.spyOn(b.getState(), "clear");
    await vi.advanceTimersByTimeAsync(HANDOFF_WAIT_MS * 2);
    expect(clear).not.toHaveBeenCalled();
    expect(b.getState().status).toBe("authed");
    expect(b.getState().accessToken).toBe(A_TOKEN);
  });

  it("warns, and shows nothing else, when the adopted token is refused (D4)", async () => {
    const bus = createFakeBus();
    const b = createAuthStore();
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    startTab(bus, b, { createNonce: () => B_NONCE });
    const other = bus.probe();

    const expired = makeJwt({ sub: "u-1", jti: "jti-old", exp: Math.floor(NOW / 1000) - 10 });
    other.post({ v: 1, type: "session-offer", nonce: B_NONCE, token: expired });
    await flush();

    expect(warn).toHaveBeenCalledWith("[auth] session handoff refused:", "expired");
    expect(b.getState().status).toBe("anon");
  });

  it("test_handoff_adoption_rejection_clears_only_while_authenticating", async () => {
    // A REJECTED adoption (not a refused one): `setSession` writes sessionStorage before
    // its first state change, so a quota error throws while the store is still
    // `authenticating`. Adoption already cancelled the timer, so without a handler on the
    // rejection nothing would ever leave `authenticating` — an endless spinner.
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const quota = new DOMException("quota exceeded", "QuotaExceededError");
    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw quota;
    });

    const bus = createFakeBus();
    bus.answerer(A_TOKEN);
    const b = createAuthStore();
    const setSession = vi.spyOn(b.getState(), "setSession");
    startTab(bus, b);
    await flush();

    // Anti-vacuity: the adoption really ran and really rejected.
    expect(setSession).toHaveBeenCalledWith(A_TOKEN);
    expect(setItem).toHaveBeenCalled();
    expect(b.getState().status).toBe("anon");
    expect(b.getState().accessToken).toBeNull();
    expect(warn).toHaveBeenCalledWith("[auth] session handoff refused:", quota);
    setItem.mockRestore();

    // CAS: if another path moved the store on before the rejection settled, the
    // rejection MUST NOT wipe it — the same rule as the timeout.
    const busTwo = createFakeBus();
    busTwo.answerer(A_TOKEN);
    const c = createAuthStore();
    let rejectAdoption: (error: unknown) => void = () => {};
    vi.spyOn(c.getState(), "setSession").mockImplementation(
      () =>
        new Promise((_, reject) => {
          rejectAdoption = reject;
        }),
    );
    startTab(busTwo, c);
    await flush();
    expect(c.getState().status).toBe("authenticating");
    c.setState({ status: "authed", accessToken: VALID_TOKEN });
    const clear = vi.spyOn(c.getState(), "clear");
    rejectAdoption(new Error("late failure"));
    await flush();
    expect(clear).not.toHaveBeenCalled();
    expect(c.getState().status).toBe("authed");
    expect(c.getState().accessToken).toBe(VALID_TOKEN);
  });

  it("test_handoff_times_out_at_400ms_and_clears_only_while_authenticating", async () => {
    const bus = createFakeBus();

    // Nobody answers: authenticating up to 399 ms, anon at 400 ms.
    const lonely = createAuthStore();
    startTab(bus, lonely);
    expect(lonely.getState().status).toBe("authenticating");
    await vi.advanceTimersByTimeAsync(399);
    expect(lonely.getState().status).toBe("authenticating");
    await vi.advanceTimersByTimeAsync(1);
    expect(lonely.getState().status).toBe("anon");

    // CAS: another path (a callback, an e2e setSession) moved the store on before the
    // wait expired — the timeout MUST NOT clear it.
    for (const settled of ["resolving", "authed"] as const) {
      const store = createAuthStore();
      startTab(bus, store);
      await vi.advanceTimersByTimeAsync(200);
      store.setState({ status: settled, accessToken: VALID_TOKEN });
      const clear = vi.spyOn(store.getState(), "clear");
      await vi.advanceTimersByTimeAsync(HANDOFF_WAIT_MS);
      expect(clear, settled).not.toHaveBeenCalled();
      expect(store.getState().status).toBe(settled);
      expect(store.getState().accessToken).toBe(VALID_TOKEN);
    }

    // The wait is injectable.
    const quick = createAuthStore();
    startTab(bus, quick, { waitMs: 50 });
    await vi.advanceTimersByTimeAsync(49);
    expect(quick.getState().status).toBe("authenticating");
    await vi.advanceTimersByTimeAsync(1);
    expect(quick.getState().status).toBe("anon");
  });

  it("test_handoff_does_not_request_on_excluded_routes_stored_token_or_missing_channel", async () => {
    const bus = createFakeBus();
    const listener = bus.probe();

    for (const path of ["/login", "/logout", "/auth/callback"]) {
      const store = createAuthStore();
      startTab(bus, store, { pathname: () => path });
      expect(store.getState().status, path).toBe("anon");
    }

    sessionStorage.setItem(SESSION_STORAGE_KEY, VALID_TOKEN);
    const withStoredToken = createAuthStore();
    startTab(bus, withStoredToken);
    expect(withStoredToken.getState().status).toBe("anon");
    sessionStorage.clear();

    // Not anon (the eager rehydration already moved it on): nothing to ask for.
    const resolving = createAuthStore();
    resolving.setState({ status: "resolving", accessToken: VALID_TOKEN });
    startTab(bus, resolving);
    expect(resolving.getState().status).toBe("resolving");

    const noChannel = createAuthStore();
    startTab(bus, noChannel, { createChannel: () => null });
    expect(noChannel.getState().status).toBe("anon");

    // The DEFAULT factory, in a runtime without BroadcastChannel.
    vi.stubGlobal("BroadcastChannel", undefined);
    const noBroadcastChannel = createAuthStore();
    stops.push(startSessionHandoff({ store: noBroadcastChannel, pathname: () => "/chat" }));
    expect(noBroadcastChannel.getState().status).toBe("anon");

    await flush();
    expect(listener.received).toEqual([]);

    // Anti-vacuity: the same setup on a protected route DOES ask.
    const control = createAuthStore();
    startTab(bus, control, { createNonce: () => B_NONCE });
    await flush();
    expect(control.getState().status).toBe("authenticating");
    expect(listener.received).toEqual([{ v: 1, type: "session-request", nonce: B_NONCE }]);
  });

  it("test_handoff_adoption_writes_only_session_storage", async () => {
    const bus = createFakeBus();
    bus.answerer(A_TOKEN);
    const setItem = vi.spyOn(Storage.prototype, "setItem");

    const b = createAuthStore();
    startTab(bus, b);
    await flush();

    expect(b.getState().status).toBe("authed");
    expect(sessionStorage.getItem(SESSION_STORAGE_KEY)).toBe(A_TOKEN);
    expect(setItem).toHaveBeenCalledWith(SESSION_STORAGE_KEY, A_TOKEN);
    expect(setItem.mock.contexts.every((target) => target !== localStorage)).toBe(true);
    expect(localStorage.length).toBe(0);
  });
});

// ---------------------------------------------------------------------------
// The responding tab, a received logout, stop() and broadcastLogout()
// ---------------------------------------------------------------------------

const NOW_SECONDS = NOW / 1000;
const REQUEST = { v: 1, type: "session-request", nonce: VALID_NONCE } as const;

describe("responding tab", () => {
  it("test_handoff_responder_requires_authed_and_60s_margin_and_sends_only_the_access_token", async () => {
    // exp exactly OFFER_MIN_REMAINING_MS away: answers.
    const exact = createFakeBus();
    startTab(exact, authedStore(NOW_SECONDS + OFFER_MIN_REMAINING_MS / 1000), { now: () => NOW });
    const asker = exact.probe();
    asker.post(REQUEST);
    await flush();
    expect(asker.received).toEqual([
      { v: 1, type: "session-offer", nonce: VALID_NONCE, token: A_TOKEN },
    ]);
    expect(Object.keys(asker.received[0] as object).sort()).toEqual(["nonce", "token", "type", "v"]);

    // One millisecond later the same token has 59.999 s left: silence.
    const short = createFakeBus();
    startTab(short, authedStore(NOW_SECONDS + OFFER_MIN_REMAINING_MS / 1000), { now: () => NOW + 1 });
    const shortAsker = short.probe();
    shortAsker.post(REQUEST);
    await flush();
    expect(shortAsker.received).toEqual([]);

    // 'resolving' holds a token whose permissions are still unknown: silence.
    const resolving = createFakeBus();
    const resolvingStore = authedStore(NOW_SECONDS + 3600);
    resolvingStore.setState({ status: "resolving" });
    startTab(resolving, resolvingStore, { now: () => NOW });
    const resolvingAsker = resolving.probe();
    resolvingAsker.post(REQUEST);
    await flush();
    expect(resolvingAsker.received).toEqual([]);

    // End to end with the GIVEN of the adoption scenario: a real authenticated tab
    // answers a real requesting tab, which ends up authed with that tab's token.
    const real = createFakeBus();
    startTab(real, authedStore(NOW_SECONDS + 3600));
    const b = createAuthStore();
    startTab(real, b);
    await flush();
    expect(b.getState().status).toBe("authed");
    expect(b.getState().accessToken).toBe(A_TOKEN);
  });

  it("test_handoff_received_logout_clears_without_rebroadcast", async () => {
    const bus = createFakeBus();
    // A is authed but inside the 60 s margin, so it does not answer B: B stays pending.
    const a = authedStore(NOW_SECONDS + 30);
    startTab(bus, a, { now: () => NOW });
    const b = createAuthStore();
    startTab(bus, b, { createNonce: () => B_NONCE });
    const anonOnLogin = createAuthStore();
    startTab(bus, anonOnLogin, { pathname: () => "/login" });
    const [aChannel, bChannel, anonChannel] = bus.created;
    await flush();
    expect(a.getState().status).toBe("authed");
    expect(b.getState().status).toBe("authenticating");

    const clearA = vi.spyOn(a.getState(), "clear");
    const clearB = vi.spyOn(b.getState(), "clear");
    const clearAnon = vi.spyOn(anonOnLogin.getState(), "clear");
    const postsBefore = [aChannel, bChannel, anonChannel].map((c) => c.postMessage.mock.calls.length);

    const sender = bus.probe();
    sender.post({ v: 1, type: "logout" });
    await flush();

    expect(clearA).toHaveBeenCalledOnce();
    expect(clearB).toHaveBeenCalledOnce();
    expect(clearAnon).not.toHaveBeenCalled();
    expect(a.getState().status).toBe("anon");
    expect(b.getState().status).toBe("anon");
    // Nobody re-broadcasts: no loop, no second revoke. (`logout()` itself is out of
    // reach by construction — `test_session_handoff_import_boundaries`.)
    expect([aChannel, bChannel, anonChannel].map((c) => c.postMessage.mock.calls.length)).toEqual(
      postsBefore,
    );
    expect(sender.received).toEqual([]);

    // The pending request died with the logout: its timer is gone and a late offer
    // for its nonce is not adopted.
    expect(vi.getTimerCount()).toBe(0);
    const setSessionB = vi.spyOn(b.getState(), "setSession");
    sender.post({ v: 1, type: "session-offer", nonce: B_NONCE, token: A_TOKEN });
    await flush();
    expect(setSessionB).not.toHaveBeenCalled();
  });

  it("test_a_resolving_tab_that_receives_logout_ends_anon_even_if_me_answers_late", async () => {
    // A tab whose `setSession` is still waiting on GET /me (`resolving`) receives the
    // logout. `clear()` runs at once; the /me answer arrives AFTER it and MUST NOT
    // bring the tab back to `authed` with no token (4R RESILIENCE-001 / RELIABILITY-003).
    const bus = createFakeBus();
    let answerMe!: (value: { ok: boolean; status: number; json: () => Promise<unknown> }) => void;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        () =>
          new Promise((resolve) => {
            answerMe = resolve;
          }),
      ),
    );
    const tab = createAuthStore();
    startTab(bus, tab, { pathname: () => "/login" });
    const adoption = tab.getState().setSession(VALID_TOKEN);
    expect(tab.getState().status).toBe("resolving");

    bus.probe().post({ v: 1, type: "logout" });
    await flush();
    expect(tab.getState().status).toBe("anon");

    answerMe({ ok: true, status: 200, json: async () => ME_ACTIVE });
    expect(await adoption).toEqual({ ok: false, reason: "superseded" });
    await flush();

    expect(tab.getState().status).toBe("anon");
    expect(tab.getState().claims).toBeNull();
    expect(tab.getState().accessToken).toBeNull();
    expect(sessionStorage.getItem(SESSION_STORAGE_KEY)).toBeNull();
  });
});

/** Stand-in for the runtime's BroadcastChannel, to observe the DEFAULT factory. */
function stubBroadcastChannel() {
  const instances: Array<{ name: string; postMessage: ReturnType<typeof vi.fn>; close: ReturnType<typeof vi.fn> }> = [];
  class FakeBroadcastChannel {
    onmessage: ((event: MessageEvent) => void) | null = null;
    postMessage = vi.fn();
    close = vi.fn();
    constructor(public name: string) {
      instances.push(this);
    }
  }
  vi.stubGlobal("BroadcastChannel", FakeBroadcastChannel);
  return instances;
}

describe("lifecycle", () => {
  it("test_handoff_has_no_import_side_effects_and_survives_strict_mode_restart", async () => {
    const instances = stubBroadcastChannel();
    vi.resetModules();
    const handoff = await import("@/lib/auth/sessionHandoff");
    const { authStore } = await import("@/stores/authStore");

    // Importing constructed nothing and changed nothing.
    expect(instances).toHaveLength(0);
    expect(authStore.getState().status).toBe("anon");

    // React Strict Mode: start → stop → start, with every default dependency.
    const pathname = window.location.pathname;
    window.history.pushState({}, "", "/chat");
    try {
      const firstStop = handoff.startSessionHandoff();
      expect(instances).toHaveLength(1);
      expect(instances[0].name).toBe(handoff.HANDOFF_CHANNEL_NAME);
      expect(authStore.getState().status).toBe("authenticating");
      const firstRequest = instances[0].postMessage.mock.calls[0][0] as { nonce: string };

      firstStop();
      expect(instances[0].close).toHaveBeenCalledOnce();
      expect(authStore.getState().status).toBe("anon");
      expect(vi.getTimerCount()).toBe(0);

      const secondStop = handoff.startSessionHandoff();
      stops.push(secondStop);
      expect(instances).toHaveLength(2);
      expect(authStore.getState().status).toBe("authenticating");
      const secondRequest = instances[1].postMessage.mock.calls[0][0] as { type: string; nonce: string };
      expect(secondRequest.type).toBe("session-request");
      expect(secondRequest.nonce).not.toBe(firstRequest.nonce);
    } finally {
      window.history.pushState({}, "", pathname);
    }
  });

  it("stop() after an adoption leaves the adopted session alone", async () => {
    const bus = createFakeBus();
    bus.answerer(A_TOKEN);
    const b = createAuthStore();
    const stop = startTab(bus, b);
    await flush();
    expect(b.getState().status).toBe("authed");

    stop();
    expect(b.getState().status).toBe("authed");
    expect(b.getState().accessToken).toBe(A_TOKEN);
  });

  it("broadcastLogout() posts the logout on the running channel, and never on a stopped one", async () => {
    const bus = createFakeBus();
    const listener = bus.probe();

    const stop = startTab(bus, authedStore(NOW_SECONDS + 3600));
    broadcastLogout();
    await flush();
    expect(listener.received).toEqual([{ v: 1, type: "logout" }]);

    // After stop() the channel is closed (the fake throws on a closed post), so the
    // notice must NOT go to it: it takes the one-shot fallback (next test), which opens
    // a channel through the global — absent here, so nothing is posted and nothing throws.
    stop();
    vi.stubGlobal("BroadcastChannel", undefined);
    expect(() => broadcastLogout()).not.toThrow();
    await flush();
    expect(listener.received).toHaveLength(1);
  });

  it("test_broadcast_logout_without_a_running_handoff_posts_on_a_one_shot_channel", () => {
    // A full-page load of /logout runs `logout()` before `Providers` starts the handoff
    // (child effects first), so there is no running channel yet. The notice MUST still
    // leave: on a channel opened for it alone, closed right after posting, that never
    // listens and never starts the handoff (so /logout never requests a session).
    const events: string[] = [];
    class RecordingChannel {
      static instances: RecordingChannel[] = [];
      onmessage: ((event: MessageEvent) => void) | null = null;
      posted: unknown[] = [];
      closed = false;
      constructor(public name: string) {
        RecordingChannel.instances.push(this);
      }
      postMessage(message: unknown): void {
        if (this.closed) throw new Error("InvalidStateError: posted on a closed channel");
        events.push("post");
        this.posted.push(message);
      }
      close(): void {
        events.push("close");
        this.closed = true;
      }
    }
    vi.stubGlobal("BroadcastChannel", RecordingChannel);
    const statusBefore = authStore.getState().status;

    broadcastLogout();

    expect(RecordingChannel.instances).toHaveLength(1);
    const [oneShot] = RecordingChannel.instances;
    expect(oneShot?.name).toBe(HANDOFF_CHANNEL_NAME);
    expect(oneShot?.posted).toEqual([{ v: 1, type: "logout" }]);
    expect(events).toEqual(["post", "close"]);
    expect(oneShot?.onmessage).toBeNull();
    expect(authStore.getState().status).toBe(statusBefore);

    // Each call gets its own channel: nothing is cached between calls.
    broadcastLogout();
    expect(RecordingChannel.instances).toHaveLength(2);
    expect(RecordingChannel.instances[1]?.closed).toBe(true);

    // No BroadcastChannel in the runtime: nothing to open, and nothing thrown.
    vi.stubGlobal("BroadcastChannel", undefined);
    expect(() => broadcastLogout()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
// Structural guards
// ---------------------------------------------------------------------------

/** Every module specifier a file imports: `from "x"`, `import "x"` and `import("x")`. */
function importSpecifiers(relativePath: string): string[] {
  const source = readFileSync(join(ROOT, relativePath), "utf-8");
  return Array.from(source.matchAll(/(?:\bfrom|\bimport)\s*\(?\s*["']([^"']+)["']/g), (m) => m[1]);
}

describe("structure", () => {
  it("test_session_handoff_import_boundaries", () => {
    const handoffImports = importSpecifiers("lib/auth/sessionHandoff.ts");
    const storeImports = importSpecifiers("stores/authStore.ts");
    // The HTTP layer: streaming-e-hilo-de-conversacion moved the bearer + 401 handling
    // out of client.ts into authorizedFetch.ts, which client.ts now builds on.
    const authorizedFetchImports = importSpecifiers("lib/api/authorizedFetch.ts");
    const clientImports = importSpecifiers("lib/api/client.ts");
    const httpLayerImports = [...authorizedFetchImports, ...clientImports];

    // Anti-vacuity: the scanner reads real imports out of each file, and the HTTP
    // layer is the one that touches the auth store (where a 401 clears the session).
    expect(handoffImports).toContain("@/stores/authStore");
    expect(storeImports).toContain("zustand/vanilla");
    expect(authorizedFetchImports).toContain("@/stores/authStore");
    expect(clientImports).toContain("@/lib/api/authorizedFetch");

    // The dev refresh token lives in oidc.ts: the handoff cannot reach it.
    expect(handoffImports.filter((s) => /(^|\/)oidc$/.test(s))).toEqual([]);
    // A 401 or a refused setSession clears locally and never tells the other tabs:
    // neither the store nor any file of the HTTP layer may import the handoff.
    expect(storeImports.filter((s) => s.includes("sessionHandoff"))).toEqual([]);
    expect(httpLayerImports.filter((s) => s.includes("sessionHandoff"))).toEqual([]);
  });

  it("test_every_auth_group_page_is_in_handoff_excluded_paths", () => {
    const appDir = join(ROOT, "app");
    const routes = collectTsxFiles(join(appDir, "(auth)"))
      .filter((file) => /(^|[\\/])page\.tsx$/.test(file))
      .map((file) => {
        const segments = relative(appDir, file).split(/[\\/]/).slice(0, -1);
        return "/" + segments.filter((segment) => !/^\(.*\)$/.test(segment)).join("/");
      });

    // Anti-vacuity: the group has (at least) /login, /logout and /auth/callback today.
    expect(routes.length).toBeGreaterThanOrEqual(3);
    expect(routes).toContain("/auth/callback");
    for (const route of routes) {
      expect(HANDOFF_EXCLUDED_PATHS, route).toContain(route);
    }
  });
});
