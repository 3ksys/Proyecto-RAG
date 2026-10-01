import type { Config } from "tailwindcss";
import plugin from "tailwindcss/plugin";

const FONT_FAMILY = {
  sans: ["var(--font-sans)", "system-ui", "sans-serif"],
  display: ["var(--font-display)", "sans-serif"],
};

/**
 * Which family each M3 type style renders in (rebrand-tekiio-ui): Headline L/M/S and Title
 * Large are Space Grotesk (display), everything else is Inter (sans). Tailwind's `fontSize`
 * tuple can carry size, line height, tracking and weight but NOT a family, so the family
 * half of the scale is emitted by the plugin below as a second `.text-<style>` rule. With
 * it, `text-headline-md` alone is the whole style — no `font-display` to remember.
 */
const TYPE_STYLE_FAMILY: Record<string, keyof typeof FONT_FAMILY> = {
  "headline-lg": "display",
  "headline-md": "display",
  "headline-sm": "display",
  "title-lg": "display",
  "title-md": "sans",
  "title-sm": "sans",
  "body-lg": "sans",
  "body-md": "sans",
  "body-sm": "sans",
  "label-lg": "sans",
  "label-md": "sans",
  "label-sm": "sans",
};

const typeScaleFamilies = plugin(({ addUtilities }) => {
  addUtilities(
    Object.fromEntries(
      Object.entries(TYPE_STYLE_FAMILY).map(([style, family]) => [
        `.text-${style}`,
        { fontFamily: FONT_FAMILY[family].join(", ") },
      ])
    )
  );
});

const config: Config = {
  content: [
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        card: {
          DEFAULT: "hsl(var(--card))",
          foreground: "hsl(var(--card-foreground))",
        },
        popover: {
          DEFAULT: "hsl(var(--popover))",
          foreground: "hsl(var(--popover-foreground))",
        },
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary))",
          foreground: "hsl(var(--secondary-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        accent: {
          DEFAULT: "hsl(var(--accent))",
          foreground: "hsl(var(--accent-foreground))",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive))",
          foreground: "hsl(var(--destructive-foreground))",
        },
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        /* Semantic badges */
        success: {
          DEFAULT: "hsl(var(--success))",
          foreground: "hsl(var(--success-foreground))",
        },
        warning: {
          DEFAULT: "hsl(var(--warning))",
          foreground: "hsl(var(--warning-foreground))",
        },
        danger: {
          DEFAULT: "hsl(var(--danger))",
          foreground: "hsl(var(--danger-foreground))",
        },
        /* Brand extras */
        nav: {
          DEFAULT: "hsl(var(--nav))",
          foreground: "hsl(var(--nav-foreground))",
        },
        cta: {
          DEFAULT: "hsl(var(--cta))",
          foreground: "hsl(var(--cta-foreground))",
          hover: "hsl(var(--cta-hover))",
        },
        /* Batch #2a addition (design.md Decision 2, row 1) */
        "on-secondary-container": "hsl(var(--on-secondary-container))",
        /* rebrand-tekiio-ui role additions — consumers: the home scope cards */
        "on-secondary-fixed": "hsl(var(--on-secondary-fixed))",
        "on-primary-container": "hsl(var(--on-primary-container))",
        /* rebrand-tekiio-ui status containers — consumer: the area-detail folder badges */
        "success-container": "hsl(var(--success-container))",
        "on-success-container": "hsl(var(--on-success-container))",
        "warning-container": "hsl(var(--warning-container))",
        "on-warning-container": "hsl(var(--on-warning-container))",
      },
      /* M3 state layers are opacity over the role token (spec
       * rebrand-token-set-y-state-layers). Tailwind 3's default scale has 10 but not 8 or
       * 16, and an opacity modifier outside the scale emits NO CSS — `bg-accent/16` was a
       * silent no-op before these two steps. 38 is M3's disabled-content opacity, landed
       * with its consumer (the disabled "Enviar" content, ChatComposer). */
      opacity: {
        "8": "0.08",
        "16": "0.16",
        "38": "0.38",
      },
      borderRadius: {
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
        xl: "calc(var(--radius) + 4px)",
        "2xl": "calc(var(--radius) + 12px)",
        /* Batch #2a additions (design.md Decision 2, rows 4/5) — M3 Corner/Large and
         * Corner/Extra-large. Named with an explicit "m3-" prefix instead of renumbering
         * the t-shirt scale (already skewed — 2xl = 20px = Large-increased): 16/28
         * don't fit without inverting shipped consumers. */
        "m3-lg": "16px",
        "m3-xl": "28px",
      },
      fontFamily: FONT_FAMILY,
      fontSize: {
        /* M3 type scale (rebrand-tekiio-ui, exploration.md "Typography"): size / line height /
         * tracking / weight. The family per style comes from TYPE_STYLE_FAMILY above.
         *
         * History kept because it explains the shape: headline-lg (Headline Large
         * EMPHASIZED, the login card's product name, Figma 906:21532) landed first with its
         * weight; title-lg/title-md/label-sm landed with batch #2a (design.md Decision 2,
         * rows 9/10/11). The rebrand adds tracking to every entry and Medium (500) to
         * headline-md/sm. title-sm keeps its shipped 600. */
        "headline-lg": ["2rem", { lineHeight: "2.5rem", letterSpacing: "0px", fontWeight: "500" }],
        "headline-md": ["1.75rem", { lineHeight: "2.25rem", letterSpacing: "0px", fontWeight: "500" }],
        "headline-sm": ["1.5rem", { lineHeight: "2rem", letterSpacing: "0px", fontWeight: "500" }],
        "title-lg": ["1.375rem", { lineHeight: "1.75rem", letterSpacing: "0px", fontWeight: "500" }],
        "title-md": ["1rem", { lineHeight: "1.5rem", letterSpacing: "0.15px", fontWeight: "500" }],
        "title-sm": ["0.875rem", { lineHeight: "1.25rem", letterSpacing: "0.1px", fontWeight: "600" }],
        "body-lg": ["1rem", { lineHeight: "1.5rem", letterSpacing: "0.5px", fontWeight: "400" }],
        "body-md": ["0.875rem", { lineHeight: "1.25rem", letterSpacing: "0.25px", fontWeight: "400" }],
        "body-sm": ["0.75rem", { lineHeight: "1rem", letterSpacing: "0.4px", fontWeight: "400" }],
        "label-lg": ["0.875rem", { lineHeight: "1.25rem", letterSpacing: "0.1px", fontWeight: "500" }],
        "label-md": ["0.75rem", { lineHeight: "1rem", letterSpacing: "0.5px", fontWeight: "500" }],
        "label-sm": ["0.6875rem", { lineHeight: "1rem", letterSpacing: "0.5px", fontWeight: "500" }],
      },
      boxShadow: {
        "m3-1": "0 1px 3px 1px #00000026, 0 1px 2px 0 #0000004D",
        /* Batch #2a's M3 Elevation Light/2 key is retired: its only consumer, the
         * sources drawer, moved to "sources-panel" below. Ledgered in token-ledger.test.ts. */
        /* rebrand-tekiio-ui (exploration.md "Radii / shadows"). Consumers: the Áreas table
         * and area-detail containers, and the area-detail folder cards. */
        container: "0 1px 1.5px #0000001A",
        "folder-card": "0 1px 3px #0000001A",
        /* Side shadow of the sources drawer (Figma 1873:18764). Consumer: SourcesDrawer. */
        "sources-panel": "-8px 0 6px #0000000D, -4px 0 2px #0000001A",
        /* M3 elevation 3 for menus. Consumer: the chat's "Área de consulta" listbox. */
        menu: "0 1px 3px #0000004D, 0 4px 8px 3px #00000026",
      },
      keyframes: {
        "accordion-down": {
          from: { height: "0" },
          to: { height: "var(--radix-accordion-content-height)" },
        },
        "accordion-up": {
          from: { height: "var(--radix-accordion-content-height)" },
          to: { height: "0" },
        },
      },
      animation: {
        "accordion-down": "accordion-down 0.2s ease-out",
        "accordion-up": "accordion-up 0.2s ease-out",
      },
    },
  },
  plugins: [typeScaleFamilies],
};
export default config;
