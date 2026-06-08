"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { handleCallback } from "@/lib/auth/oidc";

/**
 * OIDC callback page — handles authorization code exchange (PKCE).
 * Design §2: handleCallback exchanges code for token via oidc-client-ts,
 * calls authStore.setSession(token), then navigates to /chat (or /login on error).
 */
export default function CallbackPage() {
  const router = useRouter();

  useEffect(() => {
    handleCallback((path) => router.push(path));
  }, [router]);

  return (
    <main className="flex min-h-screen items-center justify-center">
      <p>Processing authentication...</p>
    </main>
  );
}
