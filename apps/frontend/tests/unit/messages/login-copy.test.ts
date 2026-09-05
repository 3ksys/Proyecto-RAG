/**
 * login-copy.test.ts — messages/{es,en}.json MUST NOT name a retired IdP, and MUST
 * reflect the post-S1 access model (D4: a single org; an admin creates the user row
 * and assigns a role — nobody "assigns an organization").
 *
 * WHY THE BUTTON WAS IdP-NEUTRAL FOR A WHILE — history, kept because it is the reason
 * the assertion below is worded as it is.
 * The header once said the copy "MUST reflect Google as the real IdP". That was written
 * while S2 was in flight and stopped being true before it shipped: dev still
 * authenticated with COGNITO on purpose, because the frontend and the backend have to
 * agree on the IdP or the login breaks with both halves looking correct. A button that
 * promised Google and sent you to Cognito's hosted UI was the one piece of that
 * migration that shipped ungated, and commit 65b3551 exists to undo it.
 *
 * That state is OVER. `auth.issuer` in charts/mobeats-kb/values-dev.yaml and
 * NEXT_PUBLIC_OIDC_ISSUER in .gitlab/ci/build.yml both point at Google now
 * (google-idp-and-backend-session B4), so this paragraph is history rather than a
 * description of the current wiring — said explicitly because a comment that reads as
 * present tense about a state that ended is how the next reader gets misled.
 *
 * TIGHTENED (google-idp-and-backend-session B3). The paragraph above described the
 * IdP-neutral state and said the assertion could be tightened "when the five values
 * flip to Google — not before". That is now: the frontend posts to POST /auth/session
 * and cannot work at all until B4's config lands, so the copy naming Google ships in
 * the same deployment as the flip rather than ahead of it.
 *
 * The test now requires Google to be NAMED, and still bars the retired name. Both
 * halves matter: the first stops the copy silently reverting to neutral, the second
 * stops it naming an IdP that no longer exists.
 *
 * Spec: frontend-auth (delta) ADDED requirement
 * copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1.
 */

import { describe, it, expect } from "vitest";
import es from "@/messages/es.json";
import en from "@/messages/en.json";

const LOCALES = [
  { name: "es", messages: es },
  { name: "en", messages: en },
] as const;

describe("login copy — IdP and access-model wording", () => {
  it.each(LOCALES)("test_login_copy_no_longer_mentions_keycloak ($name)", ({ messages }) => {
    expect(messages.auth.loginWith.toLowerCase()).not.toContain("keycloak");
    expect(messages.auth.loginWith.toLowerCase()).not.toContain("cognito");
  });

  it.each(LOCALES)("test_login_copy_names_google_as_the_real_idp ($name)", ({ messages }) => {
    // Accurate only from this change onward. Before it, dev authenticated against
    // Cognito and this assertion would have pinned a promise the deployment broke.
    expect(messages.auth.loginWith.toLowerCase()).toContain("google");
  });

  it.each(LOCALES)(
    "test_error_no_access_copy_reflects_post_s1_access_model ($name)",
    ({ messages }) => {
      // Post-S1 (D4, single org): the admin assigns a ROLE, not "an organization and a
      // project" — that phrasing describes a model this batch retires.
      const noAccessCopy = [
        messages.auth.errorInactiveAccount,
        messages.auth.errorNoProjectAccess,
        messages.auth.errorAccessCheckFailed,
      ].join(" ");

      expect(noAccessCopy.toLowerCase()).not.toMatch(/asign\w* una organi|assign.*an organi/);
    },
  );

  // D6 has THREE denial causes but the frontend can only distinguish two (see
  // lib/auth/oidc.ts's LoginErrorCode docstring) — exactly three messages exist, not
  // one collapsed message and not a third invented "no such account" message the
  // frontend can never actually show.
  it.each(LOCALES)("names the operator action for each distinguishable cause ($name)", ({ messages }) => {
    expect(messages.auth.errorInactiveAccount.toLowerCase()).toMatch(/reactiv/);
    // La accion cambio con el modelo de Areas y Niveles (RISK-001): el remedio ya
    // NO es "otorgar acceso a una coleccion" (eso era un `role_grants`, el eje que
    // el modelo nuevo no puebla), sino ASIGNAR un Area y un Nivel. Y se afirma el
    // VERBO, no la palabra "acceso": un mensaje puede decir "no tenes acceso" sin
    // nombrar ninguna accion, y esa asercion pasaba igual.
    expect(messages.auth.errorNoProjectAccess.toLowerCase()).toMatch(/asign|assign/);
  });

  it.each(LOCALES)(
    "the honest-generic message does not promise a specific fix ($name)",
    ({ messages }) => {
      // access_check_failed covers BOTH a transient failure and "no user record at
      // all" — it must not claim retrying will definitely work (true only for one of
      // the two causes it covers).
      expect(messages.auth.errorAccessCheckFailed.toLowerCase()).not.toMatch(
        /volv[eé].*iniciar sesi[oó]n|try again|sign in again/,
      );
    },
  );
});
