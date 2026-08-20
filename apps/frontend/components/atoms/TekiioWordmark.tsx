/**
 * TekiioWordmark — the brand lockup: the cloud mark plus the "tekiio" wordmark.
 *
 * Pure presentational atom. No hooks, no store, no HTTP.
 *
 * ## Why the mark's fill is a literal and not a token
 *
 * `#27b7c7` is the BRAND colour. It is deliberately NOT a CSS variable: the theme must
 * never be able to recolour it, because a brand mark that shifts with the palette is no
 * longer the brand mark. Every other colour in this app comes from a token; this one is
 * the documented exception. `no-hardcoded-colors.test.ts` scans Tailwind utility classes,
 * not SVG `fill` attributes, so this does not defeat that guard.
 *
 * The wordmark letters use `currentColor` so the caller controls them — they are
 * typography, not brand chrome.
 *
 * ## Provenance, and what was deliberately dropped
 *
 * Extracted from the official lockup SVG (viewBox `0 -0.027 668.1 109.227`). That source
 * is a CO-BRANDING asset — "tekiio + ORACLE NetSuite" — verified by rendering it. Only
 * the 8 paths of the Tekiio lockup itself are kept here (the cyan mark plus t, e, k, the
 * two i-dots, the i stem and o); everything from x≈276 onward — the `+` glyph, "ORACLE",
 * "NetSuite" and a third text block — is Oracle's brand and has no business in this
 * app's chrome. Dropping it is intentional; do not "restore" the full path set.
 *
 * viewBox is tightened to `0 0 262 82`, the bounding box of the kept paths.
 */

interface TekiioWordmarkProps {
  /** Rendered height in px. Width follows from the lockup's aspect ratio. */
  height?: number;
  className?: string;
}

const VIEWBOX_WIDTH = 262;
const VIEWBOX_HEIGHT = 82;

/** Brand cyan. Intentionally not a token — see the file header. */
const BRAND_CYAN = "#27b7c7";

export function TekiioWordmark({ height = 28, className }: TekiioWordmarkProps) {
  const width = Math.round((height * VIEWBOX_WIDTH) / VIEWBOX_HEIGHT);

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${VIEWBOX_WIDTH} ${VIEWBOX_HEIGHT}`}
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Tekiio"
      className={className}
    >
      {/* Cloud mark */}
      <path
        fill={BRAND_CYAN}
        d="m56.3 31.7-1.9 10.4c-1.6.3-9.6-.5-10.2.4l-4 19.1c-11.9 0-25 2.3-33.9-7.3-10-10.7-7.8-27.8 4.5-35.5 1.3-.8 4.7-2 5.2-2.5.7-.7 2.7-5.7 4.1-7.5C29.6-3.1 49-3.1 57.8 9.6c1.1 1.6 2.7 5.9 3.2 6.6.2.2 3.4 1.4 4.2 1.8 15.6 9 16.5 30.9.9 40.2-4.1 2.4-7.7 2.7-11.7 6-5.2 4.4-9.6 10.2-13.7 15.6L46.3 51c4.7-.3 9 .7 13.4-1.4 6.9-3.4 9-12.7 4.2-18.9-3.3-4.2-7.2-4.7-12.1-5.6 0-10.2-9.4-18.4-19.3-13.2-5.3 2.8-6.6 8-7.1 13.5-10.6-.6-18.6 9.7-13 19.4 4 7 12.2 6.2 19.2 6l1.5-8.9H22.7l1.9-10.4h31.6Z"
      />
      {/* "tekiio" — currentColor, so the caller owns it */}
      <g fill="currentColor">
        <path d="M104.8 17.1v8.5h8.7c.4 0 .5.9.6 1.3.1 1 .2 7.1-.6 7.1h-8.7v15.2c0 .2.6 1.7.8 1.9 2.3 3.7 7.9.5 8.5 1 0 1.5 2.6 6 2.3 7s-4.5 2.1-5.5 2.2c-5.5.5-12-.2-14.9-5.5-.6-1.2-1.8-4.7-1.8-5.9v-16h-5.4v-8.5h5.4v-8.5H105Z" />
        <path d="M151.8 46h-27.3c1.3 6.9 9.7 8.3 15.4 6 1.1-.4 3.2-2.3 4-2.1.7.2 5.3 5.4 5.2 5.9-5 6.4-16.4 7-23.6 4.4-21.3-7.9-12.6-41 12.9-35.2 6.3 1.4 13.4 8.4 13.4 15.1v6Zm-10-6.2c-1.7-10-16-9.9-17.7 0z" />
        <path d="M164.5 11.3V39l15.2-14.2h12.5l-14.6 15.5 15.7 19.5v-35h10.4V61h-22.9l-11.6-13.9c-1.3 1.2-2.4 2.5-3.7 3.7-.5.4-1.2.5-1.2.5v9.6h-10.8V11.3h10.8Z" />
        <path d="M197.1 8.3c9.9-1.7 11.2 11.9 1.5 11.9s-8.9-10.6-1.5-11.9" />
        <path d="M212.5 8.3c10.1-1.7 11 12.5.7 11.9-7.6-.5-8.1-10.6-.7-11.9" />
        <path d="M219.2 24.8V61H209s-.6-.5-.6-.6v-35s.5-.6.6-.6z" />
        <path d="M241 24.2c7.8 0 15.7 4 18.7 11.5 4.4 11.2-2.4 24.1-14.6 25.6-30.8 3.7-31.7-36.9-4.1-37.1m-.7 8.8c-11.6 1-11 20.1 1 19.9 12.2-.2 11.8-21-1-19.9" />
      </g>
    </svg>
  );
}

export default TekiioWordmark;
