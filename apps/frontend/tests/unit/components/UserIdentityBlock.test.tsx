/**
 * UserIdentityBlock.test.tsx — Strict TDD (RED first). Fase 6 (WU-6).
 *
 * Pure molecule: renders {name, roleLabel} — no store reads, no hooks. `roleLabel`
 * derivation itself is `lib/auth/roleLabel.ts`'s job (already tested, Fase 4); this
 * component just displays whatever it is given.
 *
 * Design: design.md Decision 3 ("new pure molecule {name, roleLabel}")
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { UserIdentityBlock } from "@/components/molecules/UserIdentityBlock";

describe("UserIdentityBlock", () => {
  it("renders the user's name and role line", () => {
    render(<UserIdentityBlock name="Ana García" roleLabel="Analista" />);

    expect(screen.getByText("Ana García")).toBeInTheDocument();
    expect(screen.getByText(/Rol: Analista/)).toBeInTheDocument();
  });

  it("omits the role line when roleLabel is null (ambiguous or unrecognized role)", () => {
    render(<UserIdentityBlock name="Ana García" roleLabel={null} />);

    expect(screen.getByText("Ana García")).toBeInTheDocument();
    expect(screen.queryByText(/^Rol:/)).not.toBeInTheDocument();
  });

  it("renders without any store/provider — pure, prop-driven", () => {
    expect(() =>
      render(<UserIdentityBlock name="Zeus" roleLabel="QA" />)
    ).not.toThrow();
  });

  // Lote 9 (visual-fidelity correction against Figma `1868:2726`): Figma renders the
  // identifier on the first line and "Rol: X" on a second, smaller/dimmer line —
  // never the reverse. Asserted via DOM text order (an observable fact), not a
  // className string.
  it("renders the name before the role line, in that order", () => {
    const { container } = render(
      <UserIdentityBlock name="Ana García" roleLabel="Analista" />
    );

    const text = container.textContent ?? "";
    const nameIndex = text.indexOf("Ana García");
    const roleIndex = text.indexOf("Rol: Analista");
    expect(nameIndex).toBeGreaterThanOrEqual(0);
    expect(roleIndex).toBeGreaterThan(nameIndex);
  });
});
