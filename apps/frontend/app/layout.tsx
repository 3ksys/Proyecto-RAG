import type { Metadata } from "next";
import { Familjen_Grotesk, Inter } from "next/font/google";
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

// Inter → body / UI text
const inter = Inter({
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
      className={`${familjenGrotesk.variable} ${inter.variable}`}
    >
      <body className="antialiased">
        <Providers locale={locale} messages={messages} timeZone={timeZone ?? "America/Argentina/Buenos_Aires"}>
          {children}
        </Providers>
      </body>
    </html>
  );
}
