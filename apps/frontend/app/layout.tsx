import type { Metadata } from "next";
import { getLocale, getMessages, getTimeZone } from "next-intl/server";
import "./globals.css";
import Providers from "./providers";

export const metadata: Metadata = {
  title: "Mobeats Knowledge Base",
  description: "AI-powered knowledge management platform",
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
    <html lang={locale}>
      <body className="antialiased">
        <Providers locale={locale} messages={messages} timeZone={timeZone ?? "America/Argentina/Buenos_Aires"}>
          {children}
        </Providers>
      </body>
    </html>
  );
}
