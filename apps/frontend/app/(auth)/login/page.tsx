"use client";

import { useTranslations } from "next-intl";
import { login } from "@/lib/auth/oidc";

/**
 * Login page — delegates OIDC PKCE login to lib/auth/oidc.
 * Design §2: token logic lives in lib/auth/, NOT in components.
 */
export default function LoginPage() {
  const t = useTranslations("auth");

  return (
    <main className="flex min-h-screen items-center justify-center">
      <div className="text-center">
        <h1 className="text-2xl font-bold mb-4">Mobeats Knowledge Base</h1>
        <button
          onClick={() => login()}
          className="px-4 py-2 bg-blue-600 text-white rounded"
        >
          {t("loginWith")}
        </button>
      </div>
    </main>
  );
}
