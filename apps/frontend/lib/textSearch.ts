/**
 * textSearch.ts — el normalizador de búsqueda de texto libre, escrito UNA vez.
 *
 * Pliega mayúsculas y diacríticos (NFD + quitar las marcas combinantes), así que
 * "lucia" encuentra "Lucía" y "TECNOLOGÍA" encuentra "Tecnología". El dataset de
 * esta app es español: un buscador que exige tipear el acento exacto no
 * encuentra a la mitad de la gente.
 *
 * Lo usa la tabla de Usuarios (`lib/users/usersFilter.ts`, P-10). La tabla de
 * fuentes (`lib/sourcesFilter.ts`) y la de Áreas (`lib/areas/areasFilter.ts`)
 * todavía comparan con `toLowerCase()` solo; pasarlas por acá es un cambio de
 * conducta de esas pantallas y queda fuera de este cambio.
 */

/** Rango Unicode de las marcas diacríticas combinantes que deja `NFD`. */
const COMBINING_MARKS = /[\u0300-\u036f]/g;

export function normalizeSearchText(text: string): string {
  return text.normalize("NFD").replace(COMBINING_MARKS, "").toLowerCase().trim();
}

/** True si `term` aparece dentro de `haystack`, normalizando los dos lados. */
export function includesSearchTerm(haystack: string, term: string): boolean {
  return normalizeSearchText(haystack).includes(normalizeSearchText(term));
}
