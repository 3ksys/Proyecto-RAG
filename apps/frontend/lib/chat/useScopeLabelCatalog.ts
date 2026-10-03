/**
 * useScopeLabelCatalog.ts — the i18n strings `scopeLabel` needs, read from ONE place
 * (consulta-multi-area-coleccion, P7).
 *
 * The history row (`ConversationListItem`) and the "Área de consulta" selector
 * (`AreaFolderScopeSelector`) both call this, so they cannot name the same scope two
 * ways: same function, same catalogue keys (`chat.scope.*`).
 */

import { useTranslations } from "next-intl";
import type { ScopeLabelCatalog } from "@/lib/chat/querySelection";

export function useScopeLabelCatalog(): ScopeLabelCatalog {
  const t = useTranslations("chat.scope");
  return {
    all: t("all"),
    none: t("none"),
    unavailable: t("unavailable"),
    folders: {
      publico_interno: t("folders.publico_interno"),
      restringido: t("folders.restringido"),
      confidencial: t("folders.confidencial"),
    },
  };
}
