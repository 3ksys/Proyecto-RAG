/**
 * sessionHandoff.ts — hands the session from one tab to another of the same origin.
 *
 * Spec: frontend-auth `la-sesion-se-entrega-entre-pestanas-del-mismo-origen` (design D1,
 * D2, D4 of sesion-multipestana-y-proyectos-admin).
 *
 * The access token lives in memory + the tab's OWN `sessionStorage`, so a new tab starts
 * with nothing and used to bounce to /login even with an authenticated tab open next to
 * it. This module lets that new tab ask the others over a `BroadcastChannel` and adopt
 * the first matching answer through `authStore.setSession` — the same entry point as a
 * login or a reload, so `exp` is revalidated and `GET /me` runs exactly as it would there.
 */

import type { StoreApi } from "zustand";
import { authStore, SESSION_STORAGE_KEY, type AuthStore } from "@/stores/authStore";

// ---------------------------------------------------------------------------
// Protocol constants
// ---------------------------------------------------------------------------

/**
 * How long a requesting tab waits in `authenticating` before giving up.
 *
 * A live tab answers in milliseconds (messages are not throttled the way timers are), a
 * frozen tab does not answer with any wait. 400 ms covers a ~350 ms long task in the
 * responder; it is paid once per cold anonymous load. It is a HYPOTHESIS: the two-page
 * e2e is the first real measurement.
 */
export const HANDOFF_WAIT_MS = 400;

/**
 * A tab only offers a token with at least this much life left. A token closer to its
 * expiry would be adopted only to receive a 401 right away. Same margin as the dev
 * renewal in `oidc.ts::_scheduleDevRenew`.
 */
export const OFFER_MIN_REMAINING_MS = 60_000;

/**
 * Routes that never ask for a session — every page of `app/(auth)/`:
 * - `/auth/callback` creates a NEW session from a `code`; adopting another would race it.
 * - `/logout` exists to end the session.
 * - `/login` is where an explicit login starts (and where the dev auto-login runs); it is
 *   also where a tab lands AFTER the handoff already failed.
 *
 * A structural test enumerates `app/(auth)/**\/page.tsx` and fails if a page is missing.
 */
export const HANDOFF_EXCLUDED_PATHS: readonly string[] = ["/login", "/logout", "/auth/callback"];

// ---------------------------------------------------------------------------
// Messages
// ---------------------------------------------------------------------------

export type SessionMessage =
  | { v: 1; type: "session-request"; nonce: string }
  | { v: 1; type: "session-offer"; nonce: string; token: string }
  | { v: 1; type: "logout" };

const NONCE_PATTERN = /^[A-Za-z0-9-]{16,64}$/;
const TOKEN_PATTERN = /^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/;
const TOKEN_MAX_LENGTH = 8192;

function isNonce(value: unknown): value is string {
  return typeof value === "string" && NONCE_PATTERN.test(value);
}

function isToken(value: unknown): value is string {
  return typeof value === "string" && value.length <= TOKEN_MAX_LENGTH && TOKEN_PATTERN.test(value);
}

/**
 * The ONLY way a message off the channel reaches the handoff logic. Returns the
 * canonical message, or `null` for anything else — which callers ignore in silence.
 *
 * The channel is same-origin, but a bundle of another version also speaks on it, and so
 * does any script of the origin. `v` lets the shape change without an old bundle
 * misreading a new message. The returned object is rebuilt from the validated fields, so
 * an extra key on the wire never travels further.
 */
export function parseSessionMessage(data: unknown): SessionMessage | null {
  if (typeof data !== "object" || data === null || Array.isArray(data)) return null;
  const message = data as Record<string, unknown>;
  if (message.v !== 1) return null;

  switch (message.type) {
    case "session-request":
      return isNonce(message.nonce) ? { v: 1, type: "session-request", nonce: message.nonce } : null;
    case "session-offer":
      return isNonce(message.nonce) && isToken(message.token)
        ? { v: 1, type: "session-offer", nonce: message.nonce, token: message.token }
        : null;
    case "logout":
      return { v: 1, type: "logout" };
    default:
      return null;
  }
}

// ---------------------------------------------------------------------------
// Nonce
// ---------------------------------------------------------------------------

type NonceSource = Pick<Crypto, "getRandomValues"> & { randomUUID?: () => string };

/**
 * Correlates an offer with the request it answers. It is NOT a security control: a
 * script of the same origin can already read `sessionStorage`. What it prevents is
 * adopting a late offer, or one meant for another tab's request.
 */
export function createNonce(source: NonceSource = globalThis.crypto): string {
  if (typeof source.randomUUID === "function") return source.randomUUID();
  const bytes = new Uint8Array(16);
  source.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

// ---------------------------------------------------------------------------
// startSessionHandoff
// ---------------------------------------------------------------------------

/** Name of the `BroadcastChannel` every tab of the origin joins. */
export const HANDOFF_CHANNEL_NAME = "mobeats_kb.session";

/** The two operations the handoff needs from a channel. `BroadcastChannel` fits once wrapped. */
export interface HandoffChannel {
  postMessage(message: SessionMessage): void;
  close(): void;
}

export interface SessionHandoffDeps {
  store: StoreApi<AuthStore>;
  /**
   * Opens the channel and wires `onMessage` to every message it receives, or returns
   * `null` when the runtime has no `BroadcastChannel` — then `start` does nothing and
   * the tab behaves exactly as before this module existed.
   */
  createChannel: (name: string, onMessage: (data: unknown) => void) => HandoffChannel | null;
  pathname: () => string;
  now: () => number;
  waitMs: number;
  createNonce: () => string;
}

/**
 * Opens a `BroadcastChannel` with NO handler attached, or returns `null` when the runtime
 * has none. The single place that touches the global: the handoff's default factory
 * wires its handler on top, and `broadcastLogout`'s one-shot fallback never does.
 */
function openBroadcastChannel(name: string): BroadcastChannel | null {
  return typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(name);
}

function defaultCreateChannel(
  name: string,
  onMessage: (data: unknown) => void,
): HandoffChannel | null {
  const channel = openBroadcastChannel(name);
  if (channel === null) return null;
  channel.onmessage = (event: MessageEvent) => onMessage(event.data);
  return {
    postMessage: (message) => channel.postMessage(message),
    close: () => channel.close(),
  };
}

const HANDOFF_REFUSED_WARNING = "[auth] session handoff refused:";

/** The channel of the running handoff, for `broadcastLogout`. `null` when not started. */
let activeChannel: HandoffChannel | null = null;

/**
 * Joins the handoff channel and returns `stop()`.
 *
 * Deliberately NOT started at import (design D1): starting there would open a channel and
 * put `authenticating` in every vitest file that imports the store. `app/providers.tsx`
 * calls it from a mount `useEffect` and returns `stop` as the cleanup, which is what makes
 * React Strict Mode's `start → stop → start` safe.
 *
 * As the REQUESTING tab, `start` asks only when there is no token in `sessionStorage`,
 * the store is `anon` and the route is not in `HANDOFF_EXCLUDED_PATHS`. It then moves to
 * `authenticating` and waits `waitMs`. The first offer whose nonce matches the pending one
 * is adopted through `setSession` (which revalidates `exp` and calls `GET /me`). When the
 * wait expires it clears ONLY if the store is still `authenticating` — a compare-and-set,
 * so a session another path established meanwhile is never wiped.
 */
export function startSessionHandoff(overrides: Partial<SessionHandoffDeps> = {}): () => void {
  const deps: SessionHandoffDeps = {
    store: authStore,
    createChannel: defaultCreateChannel,
    pathname: () => window.location.pathname,
    now: () => Date.now(),
    waitMs: HANDOFF_WAIT_MS,
    createNonce: () => createNonce(),
    ...overrides,
  };
  const { store } = deps;

  let pendingNonce: string | null = null;
  let timer: ReturnType<typeof setTimeout> | null = null;

  function cancelTimer(): void {
    if (timer !== null) clearTimeout(timer);
    timer = null;
  }

  /** The timeout's compare-and-set: clears ONLY a store still waiting on this handoff. */
  function clearIfStillAuthenticating(): void {
    if (store.getState().status === "authenticating") store.getState().clear();
  }

  /**
   * A REFUSED adoption (`ok: false`) already left the store `anon`. A REJECTED one did
   * not: `setSession` writes `sessionStorage` before its first state change, so a quota
   * error throws while the store is still `authenticating` — and the timer is already
   * cancelled, so nothing else would ever leave that state (an endless spinner). The
   * rejection therefore gets the timeout's same compare-and-set.
   */
  function adopt(token: string): void {
    pendingNonce = null;
    cancelTimer();
    store
      .getState()
      .setSession(token)
      .then(
        (result) => {
          if (!result.ok) console.warn(HANDOFF_REFUSED_WARNING, result.reason);
        },
        (error: unknown) => {
          console.warn(HANDOFF_REFUSED_WARNING, error);
          clearIfStillAuthenticating();
        },
      );
  }

  /**
   * Answers only from a tab that is fully `authed` and whose token still has at least
   * `OFFER_MIN_REMAINING_MS` of life. The offer carries the access token and nothing
   * else: this module never imports `oidc.ts`, so the dev refresh token is out of reach.
   */
  function answer(nonce: string): void {
    const { status, accessToken, claims } = store.getState();
    if (status !== "authed" || accessToken === null || claims === null) return;
    if (claims.exp * 1000 - deps.now() < OFFER_MIN_REMAINING_MS) return;
    channel?.postMessage({ v: 1, type: "session-offer", nonce, token: accessToken });
  }

  /**
   * Another tab logged out. Clears locally and NEVER re-broadcasts or calls `logout()`:
   * no loop, and no second server-side revocation.
   */
  function onLogout(): void {
    if (store.getState().status === "anon") return;
    pendingNonce = null;
    cancelTimer();
    store.getState().clear();
  }

  function onMessage(data: unknown): void {
    const message = parseSessionMessage(data);
    if (message === null) return;
    switch (message.type) {
      case "session-offer":
        if (pendingNonce !== null && message.nonce === pendingNonce) adopt(message.token);
        return;
      case "session-request":
        answer(message.nonce);
        return;
      case "logout":
        onLogout();
        return;
    }
  }

  const channel = deps.createChannel(HANDOFF_CHANNEL_NAME, onMessage);
  if (channel === null) return () => {};
  activeChannel = channel;

  const shouldRequest =
    window.sessionStorage.getItem(SESSION_STORAGE_KEY) === null &&
    store.getState().status === "anon" &&
    !HANDOFF_EXCLUDED_PATHS.includes(deps.pathname());

  if (shouldRequest) {
    pendingNonce = deps.createNonce();
    store.setState({ status: "authenticating" });
    channel.postMessage({ v: 1, type: "session-request", nonce: pendingNonce });
    timer = setTimeout(() => {
      timer = null;
      pendingNonce = null;
      clearIfStillAuthenticating();
    }, deps.waitMs);
  }

  /**
   * Closes the channel and cancels the timer. A request still pending goes back
   * `authenticating → anon`, so Strict Mode's second `start` finds `anon` and asks again.
   */
  return () => {
    cancelTimer();
    if (pendingNonce !== null) {
      pendingNonce = null;
      if (store.getState().status === "authenticating") store.setState({ status: "anon" });
    }
    if (activeChannel === channel) activeChannel = null;
    channel.close();
  };
}

/**
 * Tells the other tabs this session ended. Called by `oidc.ts::logout` after its own
 * `clear()`. The notice MUST always leave (frontend-auth `logout-limpia-token-y-revoca-sesion`).
 *
 * With the handoff running, it goes out on that channel. WITHOUT it — the case that
 * matters is a full-page load of `/logout`, whose mount effect runs `logout()` BEFORE the
 * effect of its parent `Providers` starts the handoff (React runs child effects first) —
 * it goes out on a ONE-SHOT channel: opened for this message, closed right after posting
 * (a message already posted is still delivered), with no handler attached and without
 * starting the handoff, so `/logout` never asks for a session nor enters
 * `authenticating`. Moving `startSessionHandoff` to a layout effect instead would break
 * the ordering `AuthGuard` relies on (design V7). A runtime with no `BroadcastChannel`
 * gets a no-op.
 *
 * Only `logout()` broadcasts. A `clear()` caused by a 401 or by a refused `setSession`
 * stays local — `authStore.ts` and `lib/api/client.ts` do not import this module.
 */
export function broadcastLogout(): void {
  const message: SessionMessage = { v: 1, type: "logout" };
  if (activeChannel !== null) {
    activeChannel.postMessage(message);
    return;
  }
  const oneShot = openBroadcastChannel(HANDOFF_CHANNEL_NAME);
  if (oneShot === null) return;
  try {
    oneShot.postMessage(message);
  } finally {
    oneShot.close();
  }
}
