"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { login, devAutoLogin, type LoginErrorCode } from "@/lib/auth/oidc";

/**
 * Login page — delegates OIDC PKCE login to lib/auth/oidc.
 * Design §2: token logic lives in lib/auth/, NOT in components.
 *
 * DEV/DEMO bypass: when NEXT_PUBLIC_DEV_AUTOLOGIN === "true", auto-authenticates
 * with the seeded local user (no interactive Keycloak screen) and lands on / (the
 * same post-login destination as the real OIDC callback — lib/auth/oidc.ts's
 * handleCallback). Falls back to the manual button if the auto-login fails. Off by
 * default.
 */
const DEV_AUTOLOGIN = process.env.NEXT_PUBLIC_DEV_AUTOLOGIN === "true";

/**
 * ?error=<code> from handleCallback / silentRenew -> message key in messages/*.json.
 *
 * Typed as Record<LoginErrorCode, …> so a NEW code without an entry here fails the
 * build. Note what this does NOT cover: nothing ties these values to actual keys in
 * messages/*.json, so adding an entry and forgetting the translation still degrades at
 * runtime (next-intl renders the raw key). Check both locale files by hand.
 */
const ERROR_MESSAGE_KEY: Record<LoginErrorCode, string> = {
  inactive_account: "errorInactiveAccount",
  no_project_access: "errorNoProjectAccess",
  access_check_failed: "errorAccessCheckFailed",
  invalid_token: "errorInvalidToken",
  callback_failed: "errorCallbackFailed",
};

/**
 * Object.hasOwn, NOT `code in ERROR_MESSAGE_KEY`: `in` walks the prototype chain, so
 * ?error=constructor (or toString, valueOf, __proto__…) passed the guard and resolved
 * to a FUNCTION instead of a message key — skipping the fallback and breaking the one
 * guarantee this page owes the user: always say something.
 */
function isLoginErrorCode(code: string): code is LoginErrorCode {
  return Object.hasOwn(ERROR_MESSAGE_KEY, code);
}

export default function LoginPage() {
  const t = useTranslations("auth");
  const router = useRouter();
  const searchParams = useSearchParams();
  const [autoLoginFailed, setAutoLoginFailed] = useState(false);

  // An unmapped code still shows the generic message — a silent screen is the very
  // failure this replaces.
  const errorCode = searchParams.get("error");
  const errorKey = errorCode
    ? ERROR_MESSAGE_KEY[isLoginErrorCode(errorCode) ? errorCode : "callback_failed"]
    : null;

  useEffect(() => {
    if (!DEV_AUTOLOGIN) return;
    let cancelled = false;
    void (async () => {
      const ok = await devAutoLogin();
      if (cancelled) return;
      if (ok) {
        router.replace("/");
      } else {
        setAutoLoginFailed(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [router]);

  // DEV auto-login in progress: show a spinner instead of the login button.
  if (DEV_AUTOLOGIN && !autoLoginFailed) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <div
          className="text-center"
          role="status"
          aria-label="Iniciando sesión automáticamente"
        >
          <div className="animate-spin mx-auto h-8 w-8 rounded-full border-4 border-primary border-t-transparent" />
          <p className="mt-4 text-muted-foreground">Iniciando sesión…</p>
        </div>
      </main>
    );
  }

  return (
    <main className="flex min-h-screen items-center justify-center">
      <div className="text-center">
        <h1 className="text-2xl font-bold mb-4">Tekiio Knowledge Base</h1>
        {errorKey && (
          <p
            role="alert"
            className="mx-auto mb-4 max-w-sm rounded border border-destructive/30 bg-destructive/10 px-4 py-2 text-sm text-destructive"
          >
            {t(errorKey)}
          </p>
        )}
        <button
          onClick={() => login()}
          className="px-4 py-2 bg-cta text-cta-foreground rounded hover:bg-cta-hover"
        >
          {t("loginWith")}
        </button>
      </div>
    </main>
  );
}
