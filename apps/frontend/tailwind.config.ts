import type { Config } from "tailwindcss";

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
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "sans-serif"],
      },
      fontSize: {
        /* M3 Static/Headline Large (32px / 40px, Medium = 500) — the emphasized
         * variant the login card's product name uses (Figma 906:21532). Added for
         * the same reason as the batch #2a rows below: the scale grows when a real
         * consumer for an M3 role appears, and the nearest existing entry
         * (headline-md, 28px) would have been a silent 4px deviation from the
         * design rather than a decision. fontWeight is carried here because the
         * design uses Headline Large EMPHASIZED, not the regular weight. */
        "headline-lg": ["2rem", { lineHeight: "2.5rem", fontWeight: "500" }],
        "headline-md": ["1.75rem", { lineHeight: "2.25rem" }],
        "headline-sm": ["1.5rem", { lineHeight: "2rem" }],
        "title-sm": ["0.875rem", { lineHeight: "1.25rem", fontWeight: "600" }],
        "body-lg": ["1rem", { lineHeight: "1.5rem", fontWeight: "400" }],
        "body-md": ["0.875rem", { lineHeight: "1.25rem", fontWeight: "400" }],
        "body-sm": ["0.75rem", { lineHeight: "1rem", fontWeight: "400" }],
        "label-lg": ["0.875rem", { lineHeight: "1.25rem", fontWeight: "500" }],
        "label-md": ["0.75rem", { lineHeight: "1rem", fontWeight: "500" }],
        /* Batch #2a additions (design.md Decision 2, rows 9/10/11) — M3 Static/Title
         * Large, Title Medium, Label Small. fontWeight follows the same "Medium" =
         * 500 mapping the existing label-lg/label-md entries already use; letter
         * spacing (tracking) is not modeled in this scale, consistent with every
         * other entry above. */
        "title-lg": ["1.375rem", { lineHeight: "1.75rem", fontWeight: "500" }],
        "title-md": ["1rem", { lineHeight: "1.5rem", fontWeight: "500" }],
        "label-sm": ["0.6875rem", { lineHeight: "1rem", fontWeight: "500" }],
      },
      boxShadow: {
        "m3-1": "0 1px 3px 1px #00000026, 0 1px 2px 0 #0000004D",
        /* Batch #2a addition (design.md Decision 2, row 12) — M3 Elevation Light/2.
         * Consumer: the sources drawer panel (Fase 6/WU-7a). */
        "m3-2": "0 2px 6px 2px #00000026, 0 1px 2px 0 #0000004D",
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
  plugins: [],
};
export default config;
