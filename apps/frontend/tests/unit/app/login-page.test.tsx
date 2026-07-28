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

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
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
  it("shows the no-access message when the token carried no custom claims", async () => {
    await renderLogin("error=no_access");

    expect(screen.getByRole("alert")).toHaveTextContent("errorNoAccess");
  });

  it("shows the invalid-token message for a malformed or expired token", async () => {
    await renderLogin("error=invalid_token");

    expect(screen.getByRole("alert")).toHaveTextContent("errorInvalidToken");
  });

  it("shows the generic message when the code exchange failed", async () => {
    await renderLogin("error=callback_failed");

    expect(screen.getByRole("alert")).toHaveTextContent("errorCallbackFailed");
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
    await renderLogin("error=no_access");

    expect(screen.getByRole("button")).toBeInTheDocument();
  });
});
