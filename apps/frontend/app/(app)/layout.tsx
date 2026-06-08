/**
 * (app)/layout.tsx — Protected routes layout.
 *
 * Wraps all routes under (app)/ (chat, sources) with AuthGuard.
 * Design §2: AuthGuard redirects unauthenticated users to /login.
 */

import AuthGuard from "@/components/organisms/AuthGuard";

export default function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <AuthGuard>{children}</AuthGuard>;
}
