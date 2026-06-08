import { cookies } from "next/headers";
import { getRequestConfig } from "next-intl/server";

// No-routing i18n (next-intl v4): el locale se determina por la cookie `NEXT_LOCALE`
// (la setea un language switcher), con fallback a "es". NO hay routing por segmento
// [locale] ni middleware de next-intl — por eso NO se usa `createMiddleware`. Mezclar
// el routing (middleware con locales es/en) con un app/ plano producía el error de
// build `ENVIRONMENT_FALLBACK` y dejaba `en` inalcanzable. Leer la cookie aquí fuerza
// render dinámico (cookies() es una dynamic API), que es lo correcto para páginas
// autenticadas y elimina el fallback.
const LOCALES = ["es", "en"] as const;
const DEFAULT_LOCALE: (typeof LOCALES)[number] = "es";

export default getRequestConfig(async () => {
  const cookieStore = await cookies();
  const requested = cookieStore.get("NEXT_LOCALE")?.value;
  const locale: (typeof LOCALES)[number] = LOCALES.includes(
    requested as (typeof LOCALES)[number],
  )
    ? (requested as (typeof LOCALES)[number])
    : DEFAULT_LOCALE;

  return {
    locale,
    timeZone: "America/Argentina/Buenos_Aires",
    messages: (await import(`../../messages/${locale}.json`)).default,
  };
});
