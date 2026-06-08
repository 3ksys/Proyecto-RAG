import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import LocaleSmoke from "./LocaleSmoke";
import esMessages from "../../messages/es.json";

/**
 * Smoke test for i18n integration (task 0.3).
 * Verifies that useTranslations renders the correct key from es.json.
 */
describe("LocaleSmoke — i18n smoke test", () => {
  it("renders the Spanish 'loading' key via useTranslations", () => {
    render(
      <NextIntlClientProvider locale="es" messages={esMessages}>
        <LocaleSmoke />
      </NextIntlClientProvider>
    );

    expect(screen.getByTestId("locale-smoke")).toHaveTextContent("Cargando...");
  });

  it("renders English 'loading' key when locale is en", async () => {
    const enMessages = (await import("../../messages/en.json")).default;

    render(
      <NextIntlClientProvider locale="en" messages={enMessages}>
        <LocaleSmoke />
      </NextIntlClientProvider>
    );

    expect(screen.getByTestId("locale-smoke")).toHaveTextContent("Loading...");
  });
});
