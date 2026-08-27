/**
 * pkce.test.ts — PKCE owned by us instead of by oidc-client-ts (design D9).
 *
 * The verifier now has to reach the BACKEND, because the backend is what performs the
 * code exchange (Google refuses it without `client_secret`). oidc-client-ts keeps its
 * verifier in library-internal `stateStore` keys, so we mint and store our own.
 *
 * Two of these tests pin security properties rather than behaviour:
 *
 * - `consumeFlow` clears storage even on a state MISMATCH. A verifier that survived a
 *   failed callback could be replayed against a second code, which is the reuse PKCE
 *   exists to prevent.
 * - Nothing is written to `localStorage`. The verifier is a flow secret; `localStorage`
 *   outlives the tab and is readable by any script that reaches the origin (risk R6).
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import {
  authorizationUrl,
  beginFlow,
  challengeFor,
  consumeFlow,
} from "@/lib/auth/pkce";

const VERIFIER_KEY = "mobeats_kb.pkce_verifier";
const STATE_KEY = "mobeats_kb.pkce_state";

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
});

describe("challengeFor", () => {
  it("produces the RFC 7636 S256 challenge for the reference verifier", async () => {
    // RFC 7636 Appendix B: this verifier/challenge pair is the spec's own vector, so a
    // passing assertion means the implementation matches the standard rather than
    // merely matching itself.
    const verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk";
    const expected = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM";

    expect(await challengeFor(verifier)).toBe(expected);
  });

  it("is base64url, with no padding and no + or /", async () => {
    const challenge = await challengeFor("some-verifier-value-long-enough-to-hash");

    expect(challenge).not.toMatch(/[+/=]/);
  });
});

describe("beginFlow", () => {
  it("persists the verifier and state in sessionStorage before the redirect", async () => {
    const flow = await beginFlow();

    expect(sessionStorage.getItem(VERIFIER_KEY)).toBe(flow.verifier);
    expect(sessionStorage.getItem(STATE_KEY)).toBe(flow.state);
  });

  it("writes NOTHING to localStorage", async () => {
    await beginFlow();

    expect(localStorage.length).toBe(0);
  });

  it("mints a verifier of at least the 43 characters RFC 7636 requires", async () => {
    const flow = await beginFlow();

    expect(flow.verifier.length).toBeGreaterThanOrEqual(43);
  });

  it("mints a different verifier and state on every call", async () => {
    const first = await beginFlow();
    const second = await beginFlow();

    expect(first.verifier).not.toBe(second.verifier);
    expect(first.state).not.toBe(second.state);
  });

  it("returns a challenge that matches the verifier it stored", async () => {
    const flow = await beginFlow();

    expect(flow.challenge).toBe(await challengeFor(flow.verifier));
  });
});

describe("consumeFlow", () => {
  it("returns the verifier when the state matches", async () => {
    const flow = await beginFlow();

    expect(consumeFlow(flow.state)).toBe(flow.verifier);
  });

  it("clears the stored flow after a successful consume — single use", async () => {
    const flow = await beginFlow();

    consumeFlow(flow.state);

    expect(sessionStorage.getItem(VERIFIER_KEY)).toBeNull();
    expect(sessionStorage.getItem(STATE_KEY)).toBeNull();
  });

  it("returns null and STILL clears storage when the state does not match", async () => {
    // The clearing is the point. A verifier left behind after a failed callback could
    // be replayed against a second authorization code.
    await beginFlow();

    expect(consumeFlow("a-state-this-browser-never-issued")).toBeNull();
    expect(sessionStorage.getItem(VERIFIER_KEY)).toBeNull();
  });

  it("returns null when the state is absent from the callback", async () => {
    const flow = await beginFlow();
    void flow;

    expect(consumeFlow(null)).toBeNull();
  });

  it("returns null when nothing was stored — a callback this browser did not start", () => {
    expect(consumeFlow("some-state")).toBeNull();
  });
});

describe("authorizationUrl", () => {
  const base = {
    clientId: "client-123",
    redirectUri: "https://rag-kb-dev.tekiio.mobeats.io/auth/callback",
    challenge: "the-challenge",
    state: "the-state",
  };

  it("targets Google's authorize endpoint for a Google issuer", () => {
    const url = new URL(
      authorizationUrl({ ...base, issuer: "https://accounts.google.com" }),
    );

    expect(url.origin + url.pathname).toBe("https://accounts.google.com/o/oauth2/v2/auth");
  });

  it("targets the realm-relative endpoint for a Keycloak issuer", () => {
    const url = new URL(
      authorizationUrl({ ...base, issuer: "http://mobeats-kb-keycloak:8080/realms/mobeats" }),
    );

    expect(url.pathname).toBe("/realms/mobeats/protocol/openid-connect/auth");
  });

  it("carries the PKCE challenge with method S256", () => {
    const url = new URL(
      authorizationUrl({ ...base, issuer: "https://accounts.google.com" }),
    );

    expect(url.searchParams.get("code_challenge")).toBe("the-challenge");
    expect(url.searchParams.get("code_challenge_method")).toBe("S256");
    expect(url.searchParams.get("response_type")).toBe("code");
    expect(url.searchParams.get("state")).toBe("the-state");
  });

  it("requests exactly the three scopes and asks for no offline access", () => {
    // Design D7: no provider refresh token is wanted, so none is requested — that is
    // what guarantees there is none to leak. The three scopes are also what keeps this
    // client out of Google's verification process.
    const url = new URL(
      authorizationUrl({ ...base, issuer: "https://accounts.google.com" }),
    );

    expect(url.searchParams.get("scope")).toBe("openid profile email");
    expect(url.searchParams.get("access_type")).toBeNull();
    expect(url.searchParams.get("prompt")).toBeNull();
  });

  it("throws on an issuer it does not know, instead of guessing a path", () => {
    // A guessed endpoint produces a 404 the user cannot interpret. Failing here is
    // diagnosable.
    expect(() =>
      authorizationUrl({ ...base, issuer: "https://some-other-idp.example.com" }),
    ).toThrow(/authorization endpoint/i);
  });
});
