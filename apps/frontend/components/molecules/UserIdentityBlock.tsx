/**
 * UserIdentityBlock.tsx — Pure molecule: {name, roleLabel} display.
 *
 * Renders the navbar's identity block: the authenticated user's display name plus
 * an optional "Rol: <label>" line. Pure — no store reads, no hooks; `AppTopBarClient`
 * derives `name`/`roleLabel` (via `lib/auth/displayName.ts` / `lib/auth/roleLabel.ts`)
 * and passes them in as props, the same purity boundary `AppSidebar`/`AppSidebarClient`
 * use (see that still-open pair for a live example).
 *
 * `roleLabel === null` means the derivation was ambiguous or the role is unrecognized
 * (design.md Decision 4) — the line is OMITTED, never a fabricated role.
 *
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour change):
 * text is right-aligned (`items-end text-right`) — Figma renders this block flush
 * against the avatar's left edge, so both lines' right edges must line up regardless
 * of which line ("[user]" vs. "Rol: X") is longer. `AppTopBar` groups this block
 * immediately next to the avatar (see that file), the other half of this fix.
 *
 * Spec requirement: navbar-replaces-legacy-header
 * Design: design.md Decision 3
 */

interface UserIdentityBlockProps {
  name: string;
  roleLabel: string | null;
}

export function UserIdentityBlock({ name, roleLabel }: UserIdentityBlockProps) {
  return (
    <div className="flex flex-col items-end text-right leading-tight">
      <span className="text-sm font-semibold text-foreground">{name}</span>
      {roleLabel !== null && (
        <span className="text-xs text-muted-foreground">Rol: {roleLabel}</span>
      )}
    </div>
  );
}
