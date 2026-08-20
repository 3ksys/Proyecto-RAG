/**
 * GreetingHeader.test.tsx — Strict TDD (RED first). Fase 7 (WU-7), task 7.3.
 *
 * Pure molecule: two-line greeting headline (`¡Hola, {name}!` / `¿Qué necesitás hacer
 * hoy?`) + subtitle ("Elegí un módulo para empezar"), per Figma `1868:2726` and
 * design.md Decision 4. `name` is interpolated by the caller (`HomeClient`, which
 * resolves it via `lib/auth/displayName.ts` — this component takes the resolved
 * string as a prop and stays pure, no store reads).
 *
 * Spec requirement: home-greeting-and-module-grid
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
    expect(screen.getByText("Elegí un módulo para empezar")).toBeInTheDocument();
  });

  it("interpolates a different name without a fallback placeholder", () => {
    render(<GreetingHeader name="Zeus" />);

    expect(screen.getByText("¡Hola, Zeus!")).toBeInTheDocument();
    expect(screen.queryByText(/\[user\]/i)).not.toBeInTheDocument();
  });

  it("renders without any store/provider — pure component", () => {
    expect(() => render(<GreetingHeader name="Ana" />)).not.toThrow();
  });

  // 4R correction transaction, finding C3: "Elegí un módulo para empezar" next to an
  // empty module grid is an active dead end — it tells the user to do something there
  // is nothing to do. `hasModules` defaults to `true` so every test above (and every
  // existing caller) keeps the exact prior copy untouched.
  it("test_greeting_subtitle_reflects_empty_module_set (C3): swaps the call-to-action for an explicit empty-state message when hasModules is false", () => {
    render(<GreetingHeader name="Mara" hasModules={false} />);

    expect(screen.queryByText("Elegí un módulo para empezar")).not.toBeInTheDocument();
    expect(screen.getByText(/no tiene módulos asignados/i)).toBeInTheDocument();
  });

  it("keeps the original call-to-action copy when hasModules is omitted (default true)", () => {
    render(<GreetingHeader name="Mara" />);

    expect(screen.getByText("Elegí un módulo para empezar")).toBeInTheDocument();
  });
});
