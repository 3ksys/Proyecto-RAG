"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { ArrowRight, Lock } from "lucide-react";
import { TekiioWordmark } from "@/components/atoms/TekiioWordmark";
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
 * ?error=<code> from handleCallback -> message key in messages/*.json. (silentRenew
 * was the other source and is retired — design D8.)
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
  unauthorized_domain: "errorUnauthorizedDomain",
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
    <main className="flex min-h-screen items-center justify-center bg-background px-4 py-8">
      <div className="relative w-[611px] max-w-full">
        {/* Decorative halo (Figma "Ellipse 1", 476px, fill Schemes/Secondary at 50%,
            heavy blur — rebrand-tekiio-ui; it replaced the old `bg-cta` 10% halo).
            aria-hidden + pointer-events-none: it is ornament, so it must not enter
            the accessibility tree nor intercept a click aimed at the card. It sits
            BEFORE the card in DOM order rather than using a negative z-index —
            `-z-10` would push it behind `main`'s own bg-background and render it
            invisible. */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute left-1/2 top-1/2 h-[476px] w-[476px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent/50 blur-[150px]"
        />

        <section className="relative flex w-[611px] max-w-full flex-col gap-6 rounded-[20px] bg-card p-10">
          <TekiioWordmark height={30} />

          <div className="flex flex-col gap-2">
            <h1 className="text-headline-lg text-card-foreground">
              {t("productName")}
            </h1>
            <p className="text-title-lg font-normal text-input">{t("loginSubtitle")}</p>
          </div>

          <hr className="border-border" />

          {/* The design's credential block occupied this slot. With a federated IdP
              there is nothing to put here but the action itself — so the failure
              message takes the space, ABOVE the button: the user reads why the last
              attempt failed and then retries, in that order. */}
          <div className="flex flex-col gap-4">
            {errorKey && (
              <p
                role="alert"
                className="rounded border border-destructive/30 bg-destructive/10 px-4 py-2 text-body-md text-destructive"
              >
                {t(errorKey)}
              </p>
            )}

            <button
              onClick={() => login()}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-accent px-6 py-4 text-title-md text-accent-foreground hover:bg-accent/90 focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <ArrowRight aria-hidden="true" className="h-6 w-6" />
              {t("loginWith")}
            </button>

            <p className="flex items-center justify-center gap-2 text-label-lg text-input">
              <Lock aria-hidden="true" className="h-4 w-4" />
              {t("accessRestricted")}
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
