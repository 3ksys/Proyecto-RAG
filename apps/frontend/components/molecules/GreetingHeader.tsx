/**
 * GreetingHeader.tsx — Pure molecule: inicio's two-line greeting headline.
 *
 * Figma `1868:2726`: "¡Hola, [user]!" / "¿Qué necesitás hacer hoy?" + subtitle
 * "Elegí un módulo para empezar". `[user]` is a Figma placeholder token, not a
 * literal string to render — the resolved display name is passed in as `name`
 * (design.md Decision 4: `claims.name ?? claims.email ?? claims.sub`, resolved by
 * `HomeClient` via `lib/auth/displayName.ts`, the same helper the topbar uses).
 * Pure — no store reads, no hooks, same purity boundary as `UserIdentityBlock`.
 *
 * 4R correction transaction (finding C3): "Elegí un módulo para empezar" is an active
 * call-to-action, and rendering it unconditionally next to zero module cards was part
 * of the silent dead end a roleless/misprovisioned session hit — the copy tells the
 * user to do something there is nothing to do. `hasModules` swaps it for an explicit
 * empty-state message; it defaults to `true` so every pre-existing caller/test keeps
 * the exact original copy untouched.
 *
 * NOTE: the empty-state copy below is functional, neutral wording — flagged as
 * pending design/product copy review, per the correction transaction's own scope note.
 *
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour/copy
 * change): the block is centred (`items-center text-center`) — the frame's greeting
 * sits centred inside the region below the topbar, not left-aligned as before.
 *
 * Spec requirement: home-greeting-and-module-grid
 */

interface GreetingHeaderProps {
  name: string;
  /** Defaults to `true` — the original "Elegí un módulo para empezar" copy. */
  hasModules?: boolean;
}

export function GreetingHeader({ name, hasModules = true }: GreetingHeaderProps) {
  return (
    <div className="flex flex-col items-center gap-1 text-center">
      <h1 className="text-headline-md font-display font-semibold text-foreground">
        ¡Hola, {name}!
      </h1>
      <p className="text-headline-sm text-foreground">¿Qué necesitás hacer hoy?</p>
      <p className="text-body-md text-muted-foreground">
        {hasModules
          ? "Elegí un módulo para empezar"
          : "Tu cuenta todavía no tiene módulos asignados. Contactá a un administrador para solicitar acceso."}
      </p>
    </div>
  );
}
