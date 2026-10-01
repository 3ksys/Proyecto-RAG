/**
 * TekiioWordmark — the Tekiio brand lockup ("tekiio", with the two i's in the brand teal).
 *
 * Pure presentational atom. No hooks, no store, no HTTP.
 *
 * ## Why every fill is a literal and not a token
 *
 * The brand is the documented EXCEPTION to tokenization: the theme must never be able to
 * recolour a logo, because a brand mark that shifts with the palette is no longer the brand
 * mark. So both colours are literals — `#28B7C7` for the mark (the two i's) and `#F0F2E3`
 * (cream) for the letters t, e, k, o — and nothing uses `currentColor` or a `var(--…)`.
 * `no-hardcoded-colors.test.ts` scans Tailwind utility classes, not SVG `fill` attributes,
 * so this does not defeat that guard. `TekiioWordmark.test.tsx` asserts the literals.
 *
 * ## Provenance
 *
 * The paths are the clean vector exported from Figma node `2579:39407` (104.67×29.91,
 * file `7325bmdNoMfqj4s4vtkvyV`, rebrand-tekiio-ui). It contains ONLY the Tekiio lockup.
 * An earlier version was cut from a CO-BRANDING asset ("tekiio + ORACLE NetSuite"); the
 * `+`, "ORACLE" and "NetSuite" are another company's brand and have no place in this app's
 * chrome. Do not "restore" paths from that asset.
 *
 * Sizes used by the app: 105×30 on the login card, 87×25 in the sidebar. Pass the height;
 * the width follows from the lockup's aspect ratio.
 */

interface TekiioWordmarkProps {
  /** Rendered height in px. Width follows from the lockup's aspect ratio. */
  height?: number;
  className?: string;
}

const VIEWBOX_WIDTH = 104.67;
const VIEWBOX_HEIGHT = 29.9104;

/** Brand teal — the two i's. Intentionally not a token; see the file header. */
const BRAND_MARK = "#28B7C7";
/** Brand cream — the letters t, e, k, o. Intentionally not a token; see the file header. */
const BRAND_LETTERS = "#F0F2E3";

export function TekiioWordmark({ height = 30, className }: TekiioWordmarkProps) {
  const width = Math.round((height * VIEWBOX_WIDTH) / VIEWBOX_HEIGHT);

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${VIEWBOX_WIDTH} ${VIEWBOX_HEIGHT}`}
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Tekiio"
      className={className}
    >
      {/* e */}
      <path fill={BRAND_LETTERS} d="M27.5653 7.6597C21.0689 7.54627 16.1734 12.2 16.1135 18.6716C16.0715 23.194 18.4428 27.1821 22.7717 28.8328C26.4291 30.2269 30.4043 30.0149 33.8188 28.1194C35.8184 26.8179 37.4403 25.2239 38.0128 22.6L32.248 22.5851C31.3726 24.3702 29.7507 25.1075 27.6912 25.1552C24.7233 25.2239 22.5109 23.3582 22.1062 20.4537L38.1687 20.4597C38.2707 18.3522 38.1837 16.1761 37.4522 14.203C35.8844 9.96418 31.9332 7.7403 27.5683 7.66269L27.5653 7.6597ZM22.2411 16.5821C22.6758 13.6 25.1161 11.9821 27.8561 12.197C30.2514 12.3433 32.242 13.5761 32.6587 16.5672L22.2411 16.5821Z" />
      {/* t */}
      <path fill={BRAND_LETTERS} d="M12.0844 24.7701C11.179 24.809 10.2617 23.7343 10.2587 22.7881L10.2497 12.6746L15.0343 12.6597V8.14925H10.2557L10.2647 0.519403H4.23597L4.22998 8.11045L2.77602e-09 8.11642V12.6448L4.22098 12.7134L4.28694 24.2955C4.30193 26.8806 6.22355 29.0507 8.75974 29.3582C10.9812 29.6269 13.1306 29.5373 15.2711 29.2716L15.2591 24.6358L12.0844 24.7642V24.7701Z" />
      {/* k */}
      <path fill={BRAND_LETTERS} d="M60.1161 25.6597L59.1987 24.4149H59.1867L53.5478 16.8896L61.9987 8.26866L55.0946 8.14328L47.639 15.9821L47.603 0.462687H41.3794V29.2299L47.618 29.2209L47.609 23.4239C47.645 23.1522 47.7109 22.9284 47.8308 22.803L49.9113 20.6507L54.549 27.2478L55.952 29.3403L62.8231 29.3343L60.1161 25.6597Z" />
      {/* o */}
      <path fill={BRAND_LETTERS} d="M93.4702 24.8478C90.3794 24.8478 87.8762 22.0925 87.8762 18.6925C87.8762 15.2925 90.3824 12.5373 93.4702 12.5373C96.558 12.5373 99.0642 15.2925 99.0642 18.6925C99.0642 22.0925 96.558 24.8478 93.4702 24.8478ZM93.4732 7.4806C87.2887 7.4806 82.2762 12.5015 82.2762 18.6955C82.2762 24.8896 87.2887 29.9104 93.4732 29.9104C99.6578 29.9104 104.67 24.8896 104.67 18.6955C104.67 12.5015 99.6578 7.4806 93.4732 7.4806Z" />
      {/* second i — dot */}
      <path fill={BRAND_MARK} d="M80.1358 2.94328C80.1358 3.33433 80.0608 3.70746 79.9109 4.06866C79.761 4.42985 79.5512 4.74627 79.2754 5.0209C78.9996 5.29552 78.6818 5.50746 78.3221 5.6597C77.9623 5.80896 77.5876 5.88358 77.1979 5.88358C76.8081 5.88358 76.4334 5.80896 76.0737 5.6597C75.7139 5.51045 75.3961 5.29851 75.1203 5.0209C74.8445 4.74627 74.6347 4.42687 74.4848 4.06866C74.3349 3.70746 74.26 3.33433 74.26 2.94328C74.26 2.55224 74.3349 2.1791 74.4848 1.81791C74.6347 1.45672 74.8445 1.1403 75.1203 0.862687C75.3961 0.58806 75.7139 0.373134 76.0737 0.223881C76.4334 0.0746269 76.8081 0 77.1979 0C77.5876 0 77.9623 0.0746269 78.3221 0.223881C78.6818 0.373134 78.9996 0.585075 79.2754 0.862687C79.5512 1.13731 79.764 1.45672 79.9109 1.81791C80.0608 2.1791 80.1358 2.55224 80.1358 2.94328Z" />
      {/* first i — dot */}
      <path fill={BRAND_MARK} d="M70.6625 2.94328C70.6625 3.33433 70.5876 3.70746 70.4377 4.06866C70.2878 4.42985 70.0749 4.74627 69.8021 5.0209C69.5263 5.29552 69.2086 5.50746 68.8488 5.6597C68.4891 5.80896 68.1143 5.88358 67.7246 5.88358C67.3349 5.88358 66.9602 5.80896 66.6004 5.6597C66.2407 5.51045 65.9229 5.29851 65.6471 5.0209C65.3713 4.74627 65.1615 4.42687 65.0116 4.06866C64.8617 3.70746 64.7867 3.33433 64.7867 2.94328C64.7867 2.55224 64.8617 2.1791 65.0116 1.81791C65.1615 1.45672 65.3743 1.1403 65.6471 0.862687C65.9229 0.58806 66.2407 0.373134 66.6004 0.223881C66.9602 0.0746269 67.3349 0 67.7246 0C68.1143 0 68.4891 0.0746269 68.8488 0.223881C69.2086 0.373134 69.5263 0.585075 69.8021 0.862687C70.0779 1.13731 70.2878 1.45672 70.4377 1.81791C70.5876 2.1791 70.6625 2.55224 70.6625 2.94328Z" />
      {/* first i — stem */}
      <path fill={BRAND_MARK} d="M70.6086 8.1194H64.8647V29.2746H70.6086V8.1194Z" />
      {/* second i — stem */}
      <path fill={BRAND_MARK} d="M80.0698 8.11642H74.3259V29.2746H80.0698V8.11642Z" />
    </svg>
  );
}

export default TekiioWordmark;
