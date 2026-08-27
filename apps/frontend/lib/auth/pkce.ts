/**
 * PKCE, owned by us instead of by oidc-client-ts (design D9).
 *
 * WHY THIS EXISTS. After the IdP flip the authorization-code exchange happens in the
 * BACKEND — measured cause: Google refuses the exchange without `client_secret`, so it
 * cannot happen in the browser without publishing the secret in the bundle. The backend
 * therefore needs the `code_verifier`, and oidc-client-ts keeps it inside its own
 * `stateStore` under keys that are library internals. Reading it out of there would tie
 * our login to a private layout that a minor version is free to change.
 *
 * The verifier travelling to the backend does NOT weaken PKCE. It is still a per-login
 * secret generated in the browser and sent once over HTTPS, and an intercepted
 * authorization code is still useless without it. What changed is which party presents
 * the pair to the token endpoint.
 *
 * STORAGE IS `sessionStorage`, NEVER `localStorage` (risk R6). Same rule the access
 * token already follows: the verifier is a flow secret, and `localStorage` survives the
 * tab and is readable by any script that lands on the origin.
 */

const VERIFIER_KEY = "mobeats_kb.pkce_verifier";
const STATE_KEY = "mobeats_kb.pkce_state";

/** 32 random bytes, base64url — 43 characters, the RFC 7636 minimum length. */
function randomUrlSafe(bytes: number): string {
  const raw = new Uint8Array(bytes);
  crypto.getRandomValues(raw);
  return base64UrlEncode(raw);
}

function base64UrlEncode(bytes: Uint8Array): string {
  // Indexed loop rather than for..of: iterating a Uint8Array needs
  // `--downlevelIteration` under this project's tsconfig target, and turning that on
  // repo-wide to save one line here would change output for every file.
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) binary += String.fromCharCode(bytes[i]);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** S256 challenge. Plain is never used: it offers no protection over sending the code. */
export async function challengeFor(verifier: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  return base64UrlEncode(new Uint8Array(digest));
}

export interface PkceFlow {
  verifier: string;
  challenge: string;
  state: string;
}

/**
 * Start a login flow: mint a verifier + state, persist them, return them.
 *
 * Persisting BEFORE the redirect is the whole point — the browser leaves the page and
 * comes back to a fresh document, so anything held in memory is gone.
 */
export async function beginFlow(): Promise<PkceFlow> {
  const verifier = randomUrlSafe(32);
  const state = randomUrlSafe(16);
  sessionStorage.setItem(VERIFIER_KEY, verifier);
  sessionStorage.setItem(STATE_KEY, state);
  return { verifier, challenge: await challengeFor(verifier), state };
}

/**
 * Consume the stored flow, verifying `state` against what came back.
 *
 * SINGLE USE: the stored values are removed whatever the outcome, including on a state
 * mismatch. A verifier that survived a failed callback could be replayed against a
 * second code, which is exactly the reuse PKCE exists to prevent.
 *
 * Returns `null` when there is nothing stored or the state does not match — a callback
 * this browser did not start. The caller MUST treat that as a failed login rather than
 * proceeding without a verifier.
 */
export function consumeFlow(returnedState: string | null): string | null {
  const verifier = sessionStorage.getItem(VERIFIER_KEY);
  const expectedState = sessionStorage.getItem(STATE_KEY);
  sessionStorage.removeItem(VERIFIER_KEY);
  sessionStorage.removeItem(STATE_KEY);

  if (!verifier || !expectedState) return null;
  if (returnedState !== expectedState) return null;
  return verifier;
}

/**
 * Build the IdP authorization URL.
 *
 * `access_type`/`prompt` are deliberately ABSENT: no provider refresh token is wanted
 * (design D7), and not asking for one is what guarantees there is none to leak. The
 * scopes are exactly the three the request to infrastructure asked for, which is also
 * what keeps this client out of Google's verification process.
 */
export function authorizationUrl(params: {
  issuer: string;
  clientId: string;
  redirectUri: string;
  challenge: string;
  state: string;
}): string {
  const { issuer, clientId, redirectUri, challenge, state } = params;
  const query = new URLSearchParams({
    client_id: clientId,
    redirect_uri: redirectUri,
    response_type: "code",
    scope: "openid profile email",
    state,
    code_challenge: challenge,
    code_challenge_method: "S256",
  });
  return `${authorizationEndpointFor(issuer)}?${query.toString()}`;
}

/**
 * Resolve the authorize endpoint from the issuer.
 *
 * Two shapes, matched EXPLICITLY rather than by a generic rule:
 *  - Google: a fixed endpoint that is NOT `${issuer}/authorize`, so it has to be named.
 *  - Keycloak: `${issuer}/protocol/openid-connect/auth`, the realm-relative form.
 *
 * A third IdP would need its own line here. That is deliberate: guessing an endpoint
 * from an issuer produces a login that fails with a 404 the user cannot interpret,
 * whereas an unknown issuer failing loudly at build-of-URL time is diagnosable.
 */
function authorizationEndpointFor(issuer: string): string {
  const trimmed = issuer.replace(/\/+$/, "");
  if (trimmed.includes("accounts.google.com")) {
    return "https://accounts.google.com/o/oauth2/v2/auth";
  }
  if (trimmed.includes("/realms/")) {
    return `${trimmed}/protocol/openid-connect/auth`;
  }
  throw new Error(
    `Cannot derive an authorization endpoint from issuer "${issuer}". ` +
      "Add the IdP explicitly in lib/auth/pkce.ts rather than guessing a path.",
  );
}
