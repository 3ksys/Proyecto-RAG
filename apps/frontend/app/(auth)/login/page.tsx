"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { login, devAutoLogin } from "@/lib/auth/oidc";

/**
 * Login page — delegates OIDC PKCE login to lib/auth/oidc.
 * Design §2: token logic lives in lib/auth/, NOT in components.
 *
 * DEV/DEMO bypass: when NEXT_PUBLIC_DEV_AUTOLOGIN === "true", auto-authenticates
 * with the seeded local user (no interactive Keycloak screen) and lands on /chat.
 * Falls back to the manual button if the auto-login fails. Off by default.
 */
const DEV_AUTOLOGIN = process.env.NEXT_PUBLIC_DEV_AUTOLOGIN === "true";

export default function LoginPage() {
  const t = useTranslations("auth");
  const router = useRouter();
  const [autoLoginFailed, setAutoLoginFailed] = useState(false);

  useEffect(() => {
    if (!DEV_AUTOLOGIN) return;
    let cancelled = false;
    void (async () => {
      const ok = await devAutoLogin();
      if (cancelled) return;
      if (ok) {
        router.replace("/chat");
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
          <p className="mt-4 text-gray-600">Iniciando sesión…</p>
        </div>
      </main>
    );
  }

  return (
    <main className="flex min-h-screen items-center justify-center">
      <div className="text-center">
        <h1 className="text-2xl font-bold mb-4">Tekiio Knowledge Base</h1>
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
