import type { Metadata, Viewport } from "next";
import { Inter, Space_Grotesk } from "next/font/google";
import { getLocale, getMessages, getTimeZone } from "next-intl/server";
import "./globals.css";
import Providers from "./providers";

// ---- Fonts (rebrand-tekiio-ui) ----
// Space Grotesk → display: M3 Headline L/M/S and Title Large. Replaces Familjen Grotesk.
// Variable font axis (no `weight` array) — one file covers every weight the scale uses.
const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  variable: "--font-display",
  display: "swap",
});

// Inter → body / label / the rest of the M3 scale. Replaces Wix Madefor Text. Variable
// font axis, same reason as above.
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Tekiio Knowledge Base",
  description: "Plataforma de gestión del conocimiento potenciada por IA.",
};

// chat-shell-unificado: `<meta name="color-scheme" content="dark">`, so native
// controls render dark before globals.css (`:root { color-scheme: dark }`) loads.
// Next 14 reads `colorScheme` from the `viewport` export, not from `metadata`.
export const viewport: Viewport = {
  colorScheme: "dark",
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const locale = await getLocale();
  const messages = await getMessages();
  const timeZone = await getTimeZone();

  return (
    <html
      lang={locale}
      className={`${spaceGrotesk.variable} ${inter.variable}`}
    >
      <body className="antialiased">
        <Providers locale={locale} messages={messages} timeZone={timeZone ?? "America/Argentina/Buenos_Aires"}>
          {children}
        </Providers>
      </body>
    </html>
  );
}
