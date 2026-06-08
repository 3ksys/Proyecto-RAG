"use client";

import { useTranslations } from "next-intl";

/**
 * Chat page — scaffold for F2.
 * In F2, this will render ChatPanel with project selector and message list.
 */
export default function ChatPage() {
  const t = useTranslations("chat");

  return (
    <main className="flex min-h-screen flex-col p-8">
      <h1 className="text-2xl font-bold mb-4">Chat</h1>
      <p className="text-gray-500">{t("placeholder")}</p>
    </main>
  );
}
