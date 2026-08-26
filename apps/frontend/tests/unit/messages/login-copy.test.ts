/**
 * login-copy.test.ts — messages/{es,en}.json MUST NOT name a retired IdP, and MUST
 * reflect the post-S1 access model (D4: a single org; an admin creates the user row
 * and assigns a role — nobody "assigns an organization").
 *
 * WHY THE BUTTON DOES NOT NAME AN IdP, and why this test does not require it to.
 * The header used to say the copy "MUST reflect Google as the real IdP". That was
 * written while S2 was in flight and it stopped being true before it shipped: dev
 * still authenticates with COGNITO on purpose — `auth.issuer` in
 * charts/mobeats-kb/values-dev.yaml and NEXT_PUBLIC_OIDC_ISSUER in
 * .gitlab/ci/build.yml both point there until the Google Client ID exists, because
 * the frontend and the backend have to agree on the IdP or the login breaks with
 * both halves looking correct. A button that promised Google and sent you to
 * Cognito's hosted UI was the one piece of that migration that shipped ungated.
 *
 * So the copy is deliberately IdP-neutral ("Iniciar sesión" / "Sign in") and this
 * test only bars the RETIRED name. When the five values flip to Google (see
 * infra/secrets/README.md §6.3), naming Google in the copy becomes accurate and
 * this assertion can be tightened then — not before.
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
    expect(messages.auth.errorNoProjectAccess.toLowerCase()).toMatch(/acceso|access/);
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
