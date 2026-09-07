/**
 * LevelLabel.test.tsx — Strict TDD (RED first). PR6-D, unidad D.2/E.10 prereq.
 *
 * Figma `2448:7210` — component set of 3 variants (Público interno /
 * Restringido / Confidencial), 20px tall, lock icon + muted-gray text, with a
 * DISTINCT icon for Confidencial.
 *
 * Tests:
 *   test_level_label_renders_publico_interno_text
 *   test_level_label_renders_restringido_text
 *   test_level_label_renders_confidencial_text
 *   test_level_label_confidencial_uses_a_different_icon_than_the_other_two
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { LevelLabel } from "@/components/atoms/LevelLabel";

describe("LevelLabel", () => {
  it("test_level_label_renders_publico_interno_text", () => {
    render(<LevelLabel level="publico_interno" />);
    expect(screen.getByText("Público interno")).toBeInTheDocument();
  });

  it("test_level_label_renders_restringido_text", () => {
    render(<LevelLabel level="restringido" />);
    expect(screen.getByText("Restringido")).toBeInTheDocument();
  });

  it("test_level_label_renders_confidencial_text", () => {
    render(<LevelLabel level="confidencial" />);
    expect(screen.getByText("Confidencial")).toBeInTheDocument();
  });

  it("test_level_label_confidencial_uses_a_different_icon_than_the_other_two", () => {
    const { container: publico } = render(<LevelLabel level="publico_interno" />);
    const { container: restringido } = render(<LevelLabel level="restringido" />);
    const { container: confidencial } = render(<LevelLabel level="confidencial" />);

    const publicoIcon = publico.querySelector("svg")?.getAttribute("class");
    const restringidoIcon = restringido.querySelector("svg")?.getAttribute("class");
    const confidencialIcon = confidencial.querySelector("svg")?.getAttribute("class");

    expect(publicoIcon).toBe(restringidoIcon);
    expect(confidencialIcon).not.toBe(publicoIcon);
  });
});
