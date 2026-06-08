"use client";

import { useTranslations } from "next-intl";

/**
 * Sources management page — scaffold for F3.
 * In F3, this will render CreateSourceForm + source list.
 */
export default function SourcesPage() {
  const t = useTranslations("sources");

  return (
    <main className="flex min-h-screen flex-col p-8">
      <h1 className="text-2xl font-bold mb-4">{t("title")}</h1>
    </main>
  );
}
