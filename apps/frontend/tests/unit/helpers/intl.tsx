/**
 * intl.tsx — the REAL next-intl provider with the REAL catalogue, for component tests.
 *
 * rebrand-tekiio-ui moved the folder-card descriptions and the chat scope labels into
 * `messages/{es,en}.json`. A component that calls `useTranslations()` throws outside a
 * `NextIntlClientProvider`, so every test that renders one wraps it here.
 *
 * Real messages, not an echo-the-key mock (the convention `login-page.test.tsx` uses for
 * its own error codes): the assertions below these components are about the visible
 * copy, and an echoed key would let a test pass against a catalogue that lacks the key
 * — next-intl renders the raw key at runtime when a translation is missing.
 */

import type { ComponentType, ReactElement, ReactNode } from "react";
import { render, type RenderOptions } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import es from "@/messages/es.json";
import en from "@/messages/en.json";

export const MESSAGES = { es, en } as const;

export function IntlProvider({
  children,
  locale = "es",
}: {
  children: ReactNode;
  locale?: keyof typeof MESSAGES;
}) {
  return (
    <NextIntlClientProvider
      locale={locale}
      messages={MESSAGES[locale]}
      timeZone="America/Argentina/Buenos_Aires"
    >
      {children}
    </NextIntlClientProvider>
  );
}

/**
 * `render` with the provider OUTSIDE any wrapper the test passes, so a file that already
 * wraps in a QueryClientProvider keeps it. Drop-in for RTL's `render` in files that
 * render a translated component somewhere down the tree (the sidebar history rows,
 * the home cards).
 */
export function renderWithIntl(ui: ReactElement, options?: RenderOptions) {
  const Inner = options?.wrapper as ComponentType<{ children: ReactNode }> | undefined;
  function Wrapper({ children }: { children: ReactNode }) {
    return <IntlProvider>{Inner ? <Inner>{children}</Inner> : children}</IntlProvider>;
  }
  return render(ui, { ...options, wrapper: Wrapper });
}
