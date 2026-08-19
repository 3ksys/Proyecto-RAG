import type { Metadata } from "next";
import { Familjen_Grotesk, Wix_Madefor_Text } from "next/font/google";
import { getLocale, getMessages, getTimeZone } from "next-intl/server";
import "./globals.css";
import Providers from "./providers";

// ---- Fonts ----
// Familjen Grotesk → display headings (wordmark, H1, H2)
const familjenGrotesk = Familjen_Grotesk({
  subsets: ["latin"],
  variable: "--font-display",
  display: "swap",
});

// Wix Madefor Text → body / label text (M3 typography, batch #1). Variable font axis
// (no `weight` array) — smaller payload, covers 400/500/600 in one file.
const wixMadeforText = Wix_Madefor_Text({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Tekiio Knowledge Base",
  description: "Plataforma de gestión del conocimiento potenciada por IA.",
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
      className={`${familjenGrotesk.variable} ${wixMadeforText.variable}`}
    >
      <body className="antialiased">
        <Providers locale={locale} messages={messages} timeZone={timeZone ?? "America/Argentina/Buenos_Aires"}>
          {children}
        </Providers>
      </body>
    </html>
  );
}
