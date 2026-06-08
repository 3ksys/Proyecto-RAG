"use client";

import { useTranslations } from "next-intl";

/**
 * Smoke component to verify that next-intl `useTranslations` works correctly.
 * Used in the i18n smoke test (task 0.3).
 * This is a pure presentation component — props in, no side effects.
 */
export default function LocaleSmoke() {
  const t = useTranslations("common");
  return <span data-testid="locale-smoke">{t("loading")}</span>;
}
