/**
 * switch.tsx — Switch primitive, hand-rolled (no Radix counterpart is installed —
 * `@radix-ui/react-switch` is not a dependency of this app; `package.json` lists only
 * `react-dialog`/`react-hover-card`/`react-slot`/`react-tooltip`). Built the same way
 * `components/ui/text-field.tsx` was: a plain, fully-controlled element styled from
 * Tailwind tokens, following that file's own precedent of hand-rolling a primitive
 * rather than adding a dependency for one control.
 *
 * Figma migration ledger D.3 ("Nuevo usuario - modal", frame 943:23543) is this
 * primitive's first consumer — the "Activo" switch, 52×32, radius 100px. D.4/D.5
 * ("Editar usuario - modal") reuse it unchanged.
 *
 * Native `role="switch"` button (WAI-ARIA switch pattern): `aria-checked` mirrors
 * `checked`, native `disabled` blocks every activation path (keyboard AND pointer),
 * and the focus ring reuses `--ring` like every other interactive control in this repo.
 *
 * Token mapping — BY ROLE NAME, never by hex: the ON-state fill is `bg-primary`. The
 * Figma file's OWN light-mode "Primary" swatch resolves to a hex explicitly
 * DENYLISTED in `no-light-mode-tokens.test.ts`'s `LIGHT_MODE_ONLY_HEXES` list (by name
 * AND by hex — the literal is deliberately not repeated here, since that guard scans
 * every `.tsx`/`.ts`/`.css` file in `components/**`/`lib/**` for it) because this repo
 * is dark-only and ships a DIFFERENT hex for the same M3 role (`--primary: #afe9ef`,
 * see `app/globals.css`). Mapping by the token's ROLE NAME instead of copying the
 * frame's literal hex is what keeps this component on the correct side of that guard.
 * The OFF-state track reuses `--input` (already documented in `app/globals.css` as
 * "Outline — form controls, >=3:1"), which is exactly what an inactive switch TRACK
 * is. The thumb uses `--card` (Surface) for visibility against both track states; it
 * carries no text, so it is not part of the text-contrast guard (same reasoning as
 * every other decorative icon in this codebase).
 */

import * as React from "react";

import { cn } from "@/lib/utils";

export interface SwitchProps
  extends Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "role" | "type" | "onClick"> {
  /** Current ON/OFF state — fully controlled, mirrors `checked` naming on `<input type="checkbox">`. */
  checked: boolean;
  /** Called with the NEXT state on click — never called at all while `disabled`. */
  onCheckedChange: (checked: boolean) => void;
}

export const Switch = React.forwardRef<HTMLButtonElement, SwitchProps>(function Switch(
  { checked, onCheckedChange, disabled, className, ...props },
  ref
) {
  return (
    <button
      ref={ref}
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onCheckedChange(!checked)}
      className={cn(
        "peer inline-flex h-8 w-[52px] shrink-0 items-center rounded-full border-2 border-transparent transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60",
        checked ? "bg-primary" : "bg-input",
        className
      )}
      {...props}
    >
      <span
        aria-hidden="true"
        className={cn(
          "pointer-events-none block size-6 rounded-full bg-card shadow-sm transition-transform",
          checked ? "translate-x-6" : "translate-x-0"
        )}
      />
    </button>
  );
});
