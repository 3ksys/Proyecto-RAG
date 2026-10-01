/**
 * GreetingHeader.tsx — Pure molecule: inicio's two-line greeting headline.
 *
 * Figma `1868:2726` (Home V2): "¡Hola, [user]!" / "¿Qué necesitás hacer hoy?".
 * `[user]` is a Figma placeholder token, not a literal string to render — the
 * resolved display name is passed in as `name` (design.md Decision 4:
 * `claims.name ?? claims.email ?? claims.sub`, resolved by `HomeClient` via
 * `lib/auth/displayName.ts`, the same helper the topbar uses). Pure — no store
 * reads, no hooks, same purity boundary as `UserIdentityBlock`.
 *
 * PR6-C (Home V2): the third line ("Elegí un módulo para empezar" and its C3
 * empty-state sibling) is RETIRED along with `hasModules`. The redesign drops
 * the "módulo" vocabulary from Home entirely — the scope is now `General` +
 * one card per Área (`frontend-home §home-cards-son-general-y-una-por-area`),
 * and that list is NEVER empty (General always renders), so the empty-state
 * this line used to cover cannot occur anymore. Spec:
 * `home-greeting-and-module-grid` → `home-greeting-and-scope-cards` — "el
 * saludo, el subtítulo y el centrado del bloque se conservan intactos" refers
 * to exactly the two lines below, not this retired third one.
 *
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour/copy
 * change): the block is centred (`items-center text-center`) — the frame's greeting
 * sits centred inside the region below the topbar, not left-aligned as before.
 *
 * rebrand-tekiio-ui (frontend-home §home-contrato-visual-del-rebrand): the greeting is
 * `headline-lg` (Space Grotesk Medium 32/40) and the subtitle `title-lg` REGULAR. Each
 * `text-<style>` sets its own family, so `font-display` is no longer written here.
 *
 * Spec requirement: home-greeting-and-scope-cards, home-contrato-visual-del-rebrand
 */

interface GreetingHeaderProps {
  name: string;
}

export function GreetingHeader({ name }: GreetingHeaderProps) {
  return (
    <div className="flex flex-col items-center gap-1 text-center">
      <h1 className="text-headline-lg text-foreground">
        ¡Hola, {name}!
      </h1>
      <p className="text-title-lg font-normal text-foreground">¿Qué necesitás hacer hoy?</p>
    </div>
  );
}
