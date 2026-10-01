/**
 * GreetingHeader.test.tsx — Strict TDD (RED first). Fase 7 (WU-7), task 7.3.
 * PR6-C (Home V2): the third "Elegí un módulo para empezar" / empty-state line
 * is RETIRED, along with `hasModules` — see `GreetingHeader.tsx`'s header for
 * why. The saludo + subtítulo (the two MUST lines) stay exactly as they were.
 *
 * Pure molecule: two-line greeting headline (`¡Hola, {name}!` / `¿Qué necesitás hacer
 * hoy?`), per Figma `1868:2726` and design.md Decision 4. `name` is interpolated by
 * the caller (`HomeClient`, which resolves it via `lib/auth/displayName.ts` — this
 * component takes the resolved string as a prop and stays pure, no store reads.
 *
 * Spec requirement: frontend-home §home-greeting-and-module-grid → home-greeting-and-scope-cards
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { GreetingHeader } from "@/components/molecules/GreetingHeader";

describe("GreetingHeader", () => {
  // Scenario: el saludo interpola el nombre del usuario autenticado
  // _Verificacion vitest:_ test_home_greeting_interpolates_authenticated_user_name
  it("test_home_greeting_interpolates_authenticated_user_name", () => {
    render(<GreetingHeader name="Mara" />);

    expect(screen.getByText("¡Hola, Mara!")).toBeInTheDocument();
    expect(screen.getByText("¿Qué necesitás hacer hoy?")).toBeInTheDocument();
  });

  it("interpolates a different name without a fallback placeholder", () => {
    render(<GreetingHeader name="Zeus" />);

    expect(screen.getByText("¡Hola, Zeus!")).toBeInTheDocument();
    expect(screen.queryByText(/\[user\]/i)).not.toBeInTheDocument();
  });

  it("renders without any store/provider — pure component", () => {
    expect(() => render(<GreetingHeader name="Ana" />)).not.toThrow();
  });

  // PR6-C: the redesign removes the "módulo" vocabulary entirely from Home —
  // the scope is now General + Área, never a module. A leftover "Elegí un
  // módulo para empezar" (or its C3 empty-state sibling) would be a MUST-
  // colgado, the exact class of defect CLAUDE.md tracks.
  it("test_greeting_no_longer_renders_any_module_copy", () => {
    render(<GreetingHeader name="Mara" />);

    expect(screen.queryByText(/módulo/i)).not.toBeInTheDocument();
  });

  // rebrand-tekiio-ui B3, frontend-home §home-contrato-visual-del-rebrand: the greeting
  // is headline-lg display (Medium — no font-semibold override), the subtitle title-lg
  // display REGULAR. `text-<style>` sets the family, so no `font-display` either.
  it("test_greeting_uses_headline_lg_and_regular_title_lg_subtitle", () => {
    render(<GreetingHeader name="Mara" />);

    const heading = (screen.getByRole("heading", { level: 1 }).getAttribute("class") ?? "").split(/\s+/);
    expect(heading).toContain("text-headline-lg");
    expect(heading).not.toContain("font-semibold");
    expect(heading).not.toContain("font-display");
    const subtitle = (screen.getByText("¿Qué necesitás hacer hoy?").getAttribute("class") ?? "").split(/\s+/);
    expect(subtitle).toEqual(expect.arrayContaining(["text-title-lg", "font-normal"]));
  });
});
