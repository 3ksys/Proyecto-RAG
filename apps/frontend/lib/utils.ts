import { type ClassValue, clsx } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/**
 * The M3 type styles `tailwind.config.ts` declares under `fontSize`. Kept as a literal
 * (importing the Tailwind config would pull its build-time plugin into the client
 * bundle); `tests/unit/lib/utils.test.ts` iterates the real config, so a style added
 * there and not here fails that test.
 */
const M3_TYPE_STYLES = [
  "headline-lg",
  "headline-md",
  "headline-sm",
  "title-lg",
  "title-md",
  "title-sm",
  "body-lg",
  "body-md",
  "body-sm",
  "label-lg",
  "label-md",
  "label-sm",
];

/**
 * Without this, tailwind-merge reads an unknown `text-<x>` as a text COLOR, so
 * `cn("text-label-lg", "text-muted-foreground")` silently dropped the type style
 * (rebrand-tekiio-ui). Registering the styles as font sizes makes them conflict with
 * `text-sm`/`text-base` instead, which is what they are.
 */
/**
 * Same blind spot for the custom radius keys: `m3-lg`/`m3-xl` are not t-shirt sizes, so
 * `cn("rounded-m3-xl", "rounded-sm")` kept BOTH and the stylesheet order decided the
 * radius (the chat composer's 4px override of the TextField's 28px).
 */
const M3_RADII = ["m3-lg", "m3-xl"];

const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      "font-size": [{ text: M3_TYPE_STYLES }],
      rounded: [{ rounded: M3_RADII }],
    },
  },
});

/**
 * Utility function to merge Tailwind CSS class names.
 * Used by shadcn/ui components throughout the application.
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
