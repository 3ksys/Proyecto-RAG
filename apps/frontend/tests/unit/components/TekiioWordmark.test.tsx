/**
 * TekiioWordmark.test.tsx — rebrand-tekiio-ui, Batch A, unit A4. Strict TDD (RED first).
 *
 * Spec: frontend-design-system §brand-mark-tokenization-exception and
 * §rebrand-favicon-derivado-de-la-marca.
 *
 * The brand is the documented exception to tokenization: the theme must never be able to
 * recolour the logo. So the contract is that every path carries one of the two brand
 * literals (`#28B7C7` mark, `#F0F2E3` letters) and none inherits `currentColor` or a
 * `var(--…)` from its ancestors.
 */

import { readFileSync, existsSync } from "fs";
import { resolve } from "path";
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { TekiioWordmark } from "@/components/atoms/TekiioWordmark";

const ROOT = resolve(__dirname, "../../..");
const BRAND_MARK = "#28B7C7";
const BRAND_LETTERS = "#F0F2E3";

function pathDataOf(markup: string): string[] {
  const d: string[] = [];
  const re = /\bd="([^"]+)"/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(markup)) !== null) d.push(m[1]);
  return d;
}

describe("TekiioWordmark — brand literals", () => {
  it("test_wordmark_uses_brand_literals_not_current_color: rendered under an arbitrary ancestor colour, every path fills with #28B7C7 (mark) or #F0F2E3 (letters), and nothing uses currentColor or a var()", () => {
    render(
      <div style={{ color: "rgb(255, 0, 0)" }}>
        <TekiioWordmark height={30} />
      </div>
    );
    const svg = screen.getByRole("img", { name: "Tekiio" });
    const paths = Array.from(svg.querySelectorAll("path"));
    expect(paths.length).toBeGreaterThan(0);

    const fills = paths.map((p) => (p.getAttribute("fill") ?? "").toUpperCase());
    expect(fills.filter((f) => f !== BRAND_MARK && f !== BRAND_LETTERS)).toEqual([]);
    // Both brand colours are actually used — not a single-colour lockup.
    expect(new Set(fills)).toEqual(new Set([BRAND_MARK, BRAND_LETTERS]));

    expect(svg.outerHTML).not.toMatch(/currentColor/i);
    expect(svg.outerHTML).not.toMatch(/var\(--/);
  });

  it("test_wordmark_width_follows_the_figma_lockup_aspect_ratio: height 30 renders 105 wide (login) and height 25 renders 87 wide (sidebar)", () => {
    const { rerender } = render(<TekiioWordmark height={30} />);
    let svg = screen.getByRole("img", { name: "Tekiio" });
    expect([svg.getAttribute("width"), svg.getAttribute("height")]).toEqual(["105", "30"]);

    rerender(<TekiioWordmark height={25} />);
    svg = screen.getByRole("img", { name: "Tekiio" });
    expect([svg.getAttribute("width"), svg.getAttribute("height")]).toEqual(["87", "25"]);
  });
});

describe("App icon — derived from the brand mark", () => {
  it("test_app_icon_is_an_svg_derived_from_the_brand_mark: app/icon.svg exists, fills with #28B7C7, reuses only the wordmark's own mark paths, declares itself pending marketing confirmation, and the create-next-app favicon.ico is gone", () => {
    const iconPath = resolve(ROOT, "app/icon.svg");
    expect(existsSync(iconPath)).toBe(true);
    const icon = readFileSync(iconPath, "utf-8");

    expect(icon).toMatch(/<svg[\s>]/);
    expect(icon.toUpperCase()).toContain(`FILL="${BRAND_MARK}"`);
    expect(icon).toMatch(/pending marketing confirmation/i);

    // Derived, not redrawn: every path of the icon is one of the wordmark's mark paths.
    const { container } = render(<TekiioWordmark height={30} />);
    const markPaths = Array.from(container.querySelectorAll("path"))
      .filter((p) => (p.getAttribute("fill") ?? "").toUpperCase() === BRAND_MARK)
      .map((p) => p.getAttribute("d"));
    const iconPaths = pathDataOf(icon);
    expect(iconPaths.length).toBeGreaterThan(0);
    expect(iconPaths.filter((d) => !markPaths.includes(d))).toEqual([]);

    // Next serves app/favicon.ico alongside app/icon.svg; the scaffold default must not
    // keep competing with the brand icon.
    expect(existsSync(resolve(ROOT, "app/favicon.ico"))).toBe(false);
  });
});
