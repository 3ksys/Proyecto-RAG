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
 * Spec requirement: home-greeting-and-module-grid
 */

interface GreetingHeaderProps {
  name: string;
}

export function GreetingHeader({ name }: GreetingHeaderProps) {
  return (
    <div className="flex flex-col gap-1">
      <h1 className="text-headline-md font-display font-semibold text-foreground">
        ¡Hola, {name}!
      </h1>
      <p className="text-headline-sm text-foreground">¿Qué necesitás hacer hoy?</p>
      <p className="text-body-md text-muted-foreground">Elegí un módulo para empezar</p>
    </div>
  );
}
