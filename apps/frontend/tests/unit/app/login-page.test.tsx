/**
 * login-page.test.tsx — the login page MUST surface why the last attempt failed.
 *
 * A user provisioned without the Cognito custom attributes used to loop between
 * /login and /auth/callback with a blank login screen: no message, nothing to report
 * beyond "the login spins forever". handleCallback now redirects with ?error=<reason>
 * and this page is what makes that reason visible to the person who is stuck.
 *
 * useTranslations is mocked to echo its key, so the assertions pin WHICH message is
 * shown rather than its wording (wording lives in messages/*.json).
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor, cleanup } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";

// ---------------------------------------------------------------------------
// Mocks — next-intl (echo the key) and next/navigation (router + query string)
// ---------------------------------------------------------------------------

vi.mock("next-intl", () => ({
  useTranslations: () => (key: string) => key,
}));

let searchParams = new URLSearchParams();
const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
  useSearchParams: () => searchParams,
}));

vi.mock("@/lib/auth/oidc", () => ({
  login: vi.fn(),
  devAutoLogin: vi.fn().mockResolvedValue(false),
}));

async function renderLogin(query = "") {
  searchParams = new URLSearchParams(query);
  const { default: LoginPage } = await import("@/app/(auth)/login/page");
  render(<LoginPage />);
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("LoginPage — failure reason from the callback", () => {
  it("shows the inactive-account message when GET /me says the user is inactive", async () => {
    await renderLogin("error=inactive_account");

    expect(screen.getByRole("alert")).toHaveTextContent("errorInactiveAccount");
  });

  it("shows the no-project-access message when GET /me says zero project_ids", async () => {
    await renderLogin("error=no_project_access");

    expect(screen.getByRole("alert")).toHaveTextContent("errorNoProjectAccess");
  });

  it("shows the honest-generic message when GET /me itself could not be confirmed", async () => {
    await renderLogin("error=access_check_failed");

    expect(screen.getByRole("alert")).toHaveTextContent("errorAccessCheckFailed");
  });

  it("shows the invalid-token message for a malformed or expired token", async () => {
    await renderLogin("error=invalid_token");

    expect(screen.getByRole("alert")).toHaveTextContent("errorInvalidToken");
  });

  it("shows the generic message when the code exchange failed", async () => {
    await renderLogin("error=callback_failed");

    expect(screen.getByRole("alert")).toHaveTextContent("errorCallbackFailed");
  });

  it("test_login_screen_renders_a_distinct_message_for_unauthorized_domain", async () => {
    // identity-provisioning (frontend-auth ADDED requirement
    // el-callback-oidc-muestra-un-mensaje-distinto-para-dominio-no-autorizado):
    // the two renders MUST show DIFFERENT keys — useTranslations is mocked to
    // echo its key, so distinct keys is exactly what "distinct message" means
    // in this file's testing strategy (see the module docstring).
    await renderLogin("error=unauthorized_domain");
    expect(screen.getByRole("alert")).toHaveTextContent("errorUnauthorizedDomain");
    cleanup();

    await renderLogin("error=callback_failed");
    expect(screen.getByRole("alert")).toHaveTextContent("errorCallbackFailed");
    expect(screen.getByRole("alert")).not.toHaveTextContent("errorUnauthorizedDomain");
  });

  it("falls back to the generic message for an unknown error code", async () => {
    // An unmapped code must still SAY something. Silence is the bug being fixed.
    await renderLogin("error=something_new");

    expect(screen.getByRole("alert")).toHaveTextContent("errorCallbackFailed");
  });

  // A `code in obj` guard also matches Object.prototype members, so these codes used to
  // pass validation and resolve to a FUNCTION instead of a message key — the fallback
  // silently skipped, which is the failure this whole page exists to prevent.
  it.each(["constructor", "toString", "hasOwnProperty", "__proto__", "valueOf"])(
    "falls back to the generic message for the prototype-chain code %s",
    async (code) => {
      await renderLogin(`error=${code}`);

      expect(screen.getByRole("alert")).toHaveTextContent("errorCallbackFailed");
    },
  );

  it("shows no alert on a clean visit", async () => {
    await renderLogin();

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("keeps the sign-in button available so the user can retry", async () => {
    await renderLogin("error=inactive_account");

    expect(screen.getByRole("button")).toBeInTheDocument();
  });
});

// -----------------------------------------------------------------------------
// Dev auto-login bypass — corrective batch lote 8, finding G2.
//
// `NEXT_PUBLIC_DEV_AUTOLOGIN` is read into a MODULE-LEVEL const in
// `app/(auth)/login/page.tsx` (`const DEV_AUTOLOGIN = process.env...`), evaluated
// ONCE at import time — unlike `lib/auth/oidc.ts`'s own `_isDevAutoLogin()`, which
// re-reads the env var on every call. The other tests in this file always import the
// page with the env var unset, so `DEV_AUTOLOGIN` is frozen `false` for the whole
// module-cache generation they share. Exercising the bypass branch requires setting
// the env var BEFORE a fresh import — `vi.resetModules()` is what forces that
// re-evaluation (and also re-runs the `@/lib/auth/oidc` mock factory above, so the
// fresh `devAutoLogin` mock is grabbed and overridden after the reset, not before).
// -----------------------------------------------------------------------------
describe("LoginPage — dev auto-login destination (G2)", () => {
  afterEach(() => {
    delete process.env.NEXT_PUBLIC_DEV_AUTOLOGIN;
    vi.resetModules();
  });

  it("replaces to / on a successful auto-login — the same post-login destination as the real OIDC callback (lib/auth/oidc.ts::handleCallback), not /chat", async () => {
    process.env.NEXT_PUBLIC_DEV_AUTOLOGIN = "true";
    vi.resetModules();

    const oidc = await import("@/lib/auth/oidc");
    vi.mocked(oidc.devAutoLogin).mockResolvedValue(true);

    searchParams = new URLSearchParams();
    const { default: LoginPage } = await import("@/app/(auth)/login/page");
    render(<LoginPage />);

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/");
    });
    expect(replaceMock).not.toHaveBeenCalledWith("/chat");
  });
});

/**
 * The Figma frame backing this screen (file 7325bmdNoMfqj4s4vtkvyV, node 906:21520)
 * draws a CREDENTIALS form: email, password, "Mantener sesión", "¿Olvidaste tu
 * contraseña?". None of that can exist here — authentication is federated to an
 * external IdP, so the backend never sees a password and owns no recovery flow
 * (see lib/auth/oidc.ts and the archived frontend-auth spec).
 *
 * This block pins the ADAPTATION: what was taken from the design (brand lockup,
 * product name, account-type line, restricted-access notice) and what was
 * deliberately dropped. The "renders no credential controls" case is a REGRESSION
 * PIN rather than a check of new behaviour — those controls never shipped here. Its
 * value is that implementing the frame literally fails in this file instead of in
 * review, which is exactly how the previous audit of this design was lost.
 */
describe("LoginPage — Figma card adapted to a federated IdP", () => {
  it("renders the brand lockup, not a bare text heading", async () => {
    await renderLogin();
    expect(screen.getByRole("img", { name: "Tekiio" })).toBeInTheDocument();
  });

  it("names the product and states which kind of account is expected", async () => {
    await renderLogin();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("productName");
    expect(screen.getByText("loginSubtitle")).toBeInTheDocument();
  });

  it("keeps the restricted-access notice the design puts under the action", async () => {
    await renderLogin();
    expect(screen.getByText("accessRestricted")).toBeInTheDocument();
  });

  it("renders no credential controls — the IdP owns them", async () => {
    await renderLogin();
    expect(screen.queryAllByRole("textbox")).toHaveLength(0);
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByText(/contraseña|password/i)).not.toBeInTheDocument();
  });

  it("places the failure message ABOVE the retry button, so it is read before retrying", async () => {
    await renderLogin("error=callback_failed");
    const alert = screen.getByRole("alert");
    const button = screen.getByRole("button", { name: /loginWith/ });
    // Node.DOCUMENT_POSITION_FOLLOWING (4) set => button comes after the alert.
    expect(alert.compareDocumentPosition(button) & 4).toBeTruthy();
  });
});
