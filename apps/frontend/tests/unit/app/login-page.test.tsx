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
import { render, screen, waitFor, cleanup, fireEvent } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { readFileSync } from "fs";
import { resolve } from "path";
import esMessages from "../../../messages/es.json";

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

/**
 * rebrand-tekiio-ui B2 — frontend-auth §login-contrato-visual-del-rebrand-solo-google.
 *
 * `useTranslations` echoes keys in this file, so the VERBATIM copy the spec names is
 * asserted against `messages/es.json` and the page is asserted to render that key —
 * together they pin what the user reads. Class tokens are compared whole.
 */
const LOGIN_SOURCE = readFileSync(
  resolve(__dirname, "../../../app/(auth)/login/page.tsx"),
  "utf-8"
);

function classTokens(el: Element | null): string[] {
  return (el?.getAttribute("class") ?? "").split(/\s+/).filter(Boolean);
}

describe("LoginPage — rebrand visual contract, Google sign-in only", () => {
  // Scenario: el login ofrece solo el ingreso con Google
  it("test_login_renders_only_the_google_sign_in_button", async () => {
    await renderLogin();
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(1);
    expect(buttons[0]).toHaveAccessibleName("loginWith");
    expect(esMessages.auth.loginWith).toMatch(/Google/);
    expect(document.querySelector('input[type="email"], input[type="password"]')).toBeNull();
    expect(screen.queryByText(/Mantener sesión/)).not.toBeInTheDocument();
    expect(screen.queryByText(/¿Olvidaste tu contraseña\?/)).not.toBeInTheDocument();
  });

  // Scenario: el botón conserva el flujo OIDC existente
  it("test_login_button_still_starts_the_oidc_flow", async () => {
    const oidc = await import("@/lib/auth/oidc");
    await renderLogin();
    fireEvent.click(screen.getByRole("button", { name: "loginWith" }));
    expect(oidc.login).toHaveBeenCalledTimes(1);
    expect(oidc.login).toHaveBeenCalledWith();
  });

  // Scenario: el botón usa el par Secondary y el halo no usa literales
  it("test_login_button_and_glow_use_secondary_tokens", async () => {
    const { container } = await renderLoginWithContainer();
    const button = classTokens(screen.getByRole("button", { name: "loginWith" }));
    expect(button).toEqual(
      expect.arrayContaining(["w-full", "bg-accent", "text-accent-foreground", "rounded-lg", "text-title-md"])
    );
    expect(button.filter((t) => /(^|:)(bg|text)-cta/.test(t))).toEqual([]);

    const glow = classTokens(container.querySelector('[aria-hidden="true"].rounded-full'));
    expect(glow).toContain("bg-accent/50");
    expect(glow.some((t) => t.startsWith("blur"))).toBe(true);

    expect(LOGIN_SOURCE).not.toMatch(/bg-cta\/10/);
    expect(LOGIN_SOURCE.toLowerCase()).not.toMatch(/#a8bebb/);
  });

  // §login-contrato-visual-del-rebrand-solo-google: card 611 wide, Surface, radius 20;
  // title headline-lg, subtitle title-lg regular in Outline.
  it("test_login_card_is_611_wide_with_rebrand_title_and_subtitle", async () => {
    await renderLogin();
    const card = screen.getByRole("heading", { level: 1 }).closest("section");
    expect(classTokens(card)).toEqual(
      expect.arrayContaining(["w-[611px]", "bg-card", "rounded-[20px]"])
    );
    expect(classTokens(screen.getByRole("heading", { level: 1 }))).toContain("text-headline-lg");
    expect(classTokens(screen.getByText("loginSubtitle"))).toEqual(
      expect.arrayContaining(["text-title-lg", "font-normal", "text-input"])
    );
  });

  // Scenario: el pie de acceso restringido se renderiza verbatim
  it("test_login_footer_renders_restricted_access_copy", async () => {
    await renderLogin();
    expect(esMessages.auth.accessRestricted).toBe("Acceso restringido - solo personal Tekiio");
    const footer = screen.getByText("accessRestricted");
    expect(classTokens(footer)).toEqual(expect.arrayContaining(["text-label-lg", "text-input"]));
    // The lock icon precedes the copy.
    expect(footer.firstElementChild?.tagName.toLowerCase()).toBe("svg");
  });

  // Scenario: un error de acceso sigue visible con el nuevo layout
  it("test_login_still_renders_access_error_inside_card", async () => {
    await renderLogin("error=no_project_access");
    const card = screen.getByRole("heading", { level: 1 }).closest("section");
    expect(card).not.toBeNull();
    expect(card).toContainElement(screen.getByRole("alert"));
    expect(screen.getByRole("alert")).toHaveTextContent("errorNoProjectAccess");
  });
});

async function renderLoginWithContainer(query = "") {
  searchParams = new URLSearchParams(query);
  const { default: LoginPage } = await import("@/app/(auth)/login/page");
  return render(<LoginPage />);
}
