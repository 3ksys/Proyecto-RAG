/**
 * DuplicateNameDialog.test.tsx — Strict TDD (RED first).
 *
 * Pure controlled molecule, same shape as `DeleteConfirmDialog`: the caller
 * (`CreateSourceForm`) owns `open` state and both mutations. Each action
 * renders ONLY if the server enabled it — "Sobrescribir" iff `canOverwrite`,
 * "Guardar como nueva versión" iff `suggestedName` is not `null` — because
 * `overwrite_available` is a server-computed boolean that starts hardcoded
 * `false` today (source-duplicate-detection, Commit B) and becomes
 * conditional only in a later slice (D1b). This component must render
 * correctly against `false` today without needing a rewrite later.
 *
 * Spec requirement: duplicate-name-dialog-molecule-pura-controlada
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DuplicateNameDialog } from "@/components/molecules/DuplicateNameDialog";

describe("DuplicateNameDialog", () => {
  it("test_does_not_render_dialog_content_when_closed", () => {
    render(
      <DuplicateNameDialog
        open={false}
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_names_the_attempted_name_being_confirmed", () => {
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe Anual"
        existingSourceType="manual"
        suggestedName="Informe Anual (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(
      screen.getByText((_, node) =>
        node?.textContent === 'Ya existe una fuente llamada "Informe Anual"'
      )
    ).toBeInTheDocument();
  });

  // Requirement scenario: "el diálogo no ofrece sobrescribir cuando el
  // backend no la ofreció". `overwrite_available` is hardcoded `false` on
  // the server TODAY (Commit B) — this is the exact contract the whole
  // seam depends on: this molecule must render correctly against `false`.
  // _Verificación vitest:_ test_duplicate_dialog_hides_overwrite_when_unavailable
  it("test_duplicate_dialog_hides_overwrite_when_unavailable", () => {
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.queryByRole("button", { name: /sobrescribir/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /nueva versión|nueva version/i })).toBeInTheDocument();
  });

  it("test_duplicate_dialog_shows_overwrite_when_available", async () => {
    const user = userEvent.setup();
    const onOverwrite = vi.fn();
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite
        onOverwrite={onOverwrite}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    const overwriteBtn = screen.getByRole("button", { name: /sobrescribir/i });
    expect(overwriteBtn).toBeInTheDocument();
    await user.click(overwriteBtn);
    expect(onOverwrite).toHaveBeenCalledOnce();
  });

  // The suffix action must be hidden when the server exhausted the bounded
  // "(2)".."(100)" search (design.md D5) and returned `suggested_name: null`
  // — offering an action with no name to send would be a dead control.
  it("test_duplicate_dialog_hides_save_as_new_version_when_no_suggested_name", () => {
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName={null}
        canOverwrite
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(
      screen.queryByRole("button", { name: /nueva versión|nueva version/i })
    ).not.toBeInTheDocument();
  });

  it("test_confirm_save_as_new_version_calls_onSaveAsNewVersion", async () => {
    const user = userEvent.setup();
    const onSaveAsNewVersion = vi.fn();
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={onSaveAsNewVersion}
        onOpenChange={vi.fn()}
      />
    );
    await user.click(screen.getByRole("button", { name: /nueva versión|nueva version/i }));
    expect(onSaveAsNewVersion).toHaveBeenCalledOnce();
  });

  it("test_cancel_button_calls_onOpenChange_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={onOpenChange}
      />
    );
    await user.click(screen.getByRole("button", { name: /cancelar/i }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  // Both actions absent is a legal, non-dead-end state: it happens for the
  // non-authoritative client precheck (task 3.8), which knows neither
  // `overwrite_available` nor `suggested_name` — the user can still cancel
  // and pick a different name.
  it("test_both_actions_hidden_when_neither_is_available_dialog_still_renders", () => {
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName={null}
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /sobrescribir/i })).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /nueva versión|nueva version/i })
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /cancelar/i })).toBeInTheDocument();
  });

  it("test_no_error_renders_no_error_message", () => {
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.queryByTestId("duplicate-dialog-error-message")).not.toBeInTheDocument();
  });

  it("test_generic_error_renders_distinct_copy_from_timeout", () => {
    const { unmount } = render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={500}
      />
    );
    const genericMessage = screen.getByTestId("duplicate-dialog-error-message").textContent;
    unmount();

    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        isTimeout
      />
    );
    const timeoutMessage = screen.getByTestId("duplicate-dialog-error-message").textContent;

    expect(genericMessage).toBeTruthy();
    expect(timeoutMessage).toBeTruthy();
    expect(genericMessage).not.toBe(timeoutMessage);
  });

  // `existingSourceType: null` is a defensive fallback (SourceSummary.type
  // is required in practice, design.md's contract) — the description must
  // still render coherent copy, never `null`/`undefined` interpolated.
  it("test_renders_fallback_description_when_existing_source_type_is_null", () => {
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType={null}
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.getByText(/ya hay una fuente activa con este nombre/i)).toBeInTheDocument();
    expect(screen.queryByText(/tipo "/i)).not.toBeInTheDocument();
  });

  // RESIL-106 precedent (same guard as DeleteConfirmDialog): Escape must not
  // be able to discard an in-flight resubmit's outcome.
  it("test_dialog_blocks_dismissal_via_escape_while_pending", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={onOpenChange}
        isPending
      />
    );

    await user.keyboard("{Escape}");

    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("test_dialog_allows_dismissal_via_escape_when_not_pending", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite={false}
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={onOpenChange}
      />
    );

    await user.keyboard("{Escape}");

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("test_confirm_buttons_disabled_while_pending", () => {
    render(
      <DuplicateNameDialog
        open
        attemptedName="Informe"
        existingSourceType="manual"
        suggestedName="Informe (2)"
        canOverwrite
        onOverwrite={vi.fn()}
        onSaveAsNewVersion={vi.fn()}
        onOpenChange={vi.fn()}
        isPending
      />
    );
    expect(screen.getByRole("button", { name: /sobrescribir/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /nueva versión|nueva version/i })).toBeDisabled();
  });

  // Architectural boundary (same discipline as CreateSourceForm/SourcesPanel):
  // a pure molecule MUST NOT import lib/api/client, even type-only, and MUST
  // NOT call fetch itself — CreateSourceForm owns both mutations.
  // _Verificación vitest:_ test_duplicate_dialog_does_not_import_api_client_directly
  it("test_duplicate_dialog_does_not_import_api_client_directly", async () => {
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const filePath = resolve(process.cwd(), "components/molecules/DuplicateNameDialog.tsx");
    const source = readFileSync(filePath, "utf-8");
    expect(source).not.toMatch(/from\s+['"].*lib\/api\/client/);
    const nonCommentLines = source
      .split("\n")
      .filter((l) => !/^\s*(\*|\/\/)/.test(l))
      .join("\n");
    expect(nonCommentLines).not.toMatch(/\bfetch\s*\(/);
  });
});
