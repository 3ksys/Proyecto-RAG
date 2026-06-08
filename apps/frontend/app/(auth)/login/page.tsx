"use client";

import { useTranslations } from "next-intl";

/**
 * Login page — scaffold for F1.
 * In F1, this will trigger the OIDC PKCE redirect to Keycloak.
 */
export default function LoginPage() {
  const t = useTranslations("auth");

  return (
    <main className="flex min-h-screen items-center justify-center">
      <div className="text-center">
        <h1 className="text-2xl font-bold mb-4">Mobeats Knowledge Base</h1>
        <button className="px-4 py-2 bg-blue-600 text-white rounded">{t("loginWith")}</button>
      </div>
    </main>
  );
}
