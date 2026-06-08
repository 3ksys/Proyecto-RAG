import { redirect } from "next/navigation";

/**
 * Root page — redirects to the chat page (the main app entry point).
 * The AuthGuard in (app)/layout.tsx handles unauthenticated users.
 */
export default function RootPage() {
  redirect("/chat");
}
