/**
 * DeleteConfirmDialog.test.tsx — Strict TDD (RED first).
 *
 * Pure molecule over components/ui/dialog.tsx (Radix). MUST name the source
 * being deleted (hazard: near-identical source names in real data make a
 * generic confirmation dangerous). MUST render distinct copy for a 409
 * lock-timeout (retryable — a concurrent ingest holds the row lock) vs. a
 * generic failure (design.md D13, CF-2). Stays OPEN on error; closing on
 * success is the caller's responsibility (controlled `open` prop) — see
 * SourcesPanel (Phase 19), which flips `open` to false only in onSuccess.
 *
 * Spec requirement: delete-affordance-gated-by-delete-tier (dialog piece)
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DeleteConfirmDialog } from "@/components/molecules/DeleteConfirmDialog";

describe("DeleteConfirmDialog", () => {
  it("test_does_not_render_dialog_content_when_closed", () => {
    render(
      <DeleteConfirmDialog
        open={false}
        sourceName="3k_Documento BRD Funcional_Nubimetrics_Ventas"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_names_the_source_being_deleted", () => {
    render(
      <DeleteConfirmDialog
        open
        sourceName="3k_Documento BRD Funcional_Nubimetrics_Ventas"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(
      screen.getByText((_, node) =>
        node?.textContent === '¿Eliminar "3k_Documento BRD Funcional_Nubimetrics_Ventas"?'
      )
    ).toBeInTheDocument();
  });

  it("test_confirm_button_calls_onConfirm", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={onConfirm}
        onOpenChange={vi.fn()}
      />
    );
    await user.click(screen.getByRole("button", { name: /^eliminar$/i }));
    expect(onConfirm).toHaveBeenCalledOnce();
  });

  it("test_cancel_button_calls_onOpenChange_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={onOpenChange}
      />
    );
    await user.click(screen.getByRole("button", { name: /cancelar/i }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("test_409_error_renders_retryable_copy_and_stays_open", () => {
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={409}
      />
    );
    // Dialog stays open (caller did not flip `open` to false on error)
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText(/procesando|proceso|espera|esperá|de nuevo/i)).toBeInTheDocument();
  });

  it("test_generic_error_renders_distinct_copy_from_409", () => {
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={500}
      />
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    const genericMessage = screen.getByTestId("delete-error-message").textContent;
    cleanup();

    // Re-render with 409 and compare — the two messages must be different strings
    const { getByTestId } = render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={409}
      />
    );
    const retryableMessage = getByTestId("delete-error-message").textContent;

    expect(genericMessage).toBeTruthy();
    expect(retryableMessage).toBeTruthy();
    expect(genericMessage).not.toBe(retryableMessage);
  });

  it("test_no_error_renders_no_error_message", () => {
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );
    expect(screen.queryByTestId("delete-error-message")).not.toBeInTheDocument();
  });

  // RELI-002 (review correction) — FCD-3 discrimination test. FCD-3 dropped
  // the earlier `&& status == null` backward-compatibility clause from
  // `errorMessageFor`, so it is now total on `hasError` ALONE. The test
  // above (`hasError` defaults to false, `errorStatus` defaults to null)
  // does NOT discriminate this: under the OLD clause
  // `!hasError && status == null` is ALSO true for that fixture, so it
  // would pass either way. This test supplies a STALE non-null status
  // alongside `hasError=false` — the OLD guard would fall through and
  // render copy anyway; only FCD-3's `if (!hasError) return null;` renders
  // nothing here. This test FAILS if FCD-3 is reverted.
  it("test_no_error_renders_nothing_even_with_a_stale_status_present", () => {
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError={false}
        errorStatus={500}
      />
    );
    expect(screen.queryByTestId("delete-error-message")).not.toBeInTheDocument();
  });

  // RESIL-102: a network failure (offline, DNS, CORS/preflight rejection)
  // throws a statusless TypeError, not an ApiError — `errorStatus` alone is
  // null/undefined in that case. The dialog must still render SOME error
  // copy, driven by the presence of an error (`hasError`), not by whether a
  // status could be parsed from it.
  it("test_statusless_error_still_renders_generic_error_message", () => {
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={null}
      />
    );
    expect(screen.getByTestId("delete-error-message")).toBeInTheDocument();
  });

  // Task 2.5 (design.md D5/D6/D12) — a timeout is neither "confirmed
  // deleted" nor "confirmed failed": the copy must say the outcome is
  // UNKNOWN and never claim the delete did not happen, and it must be
  // textContent-distinct from both the 409 and the generic 500 copy.
  it("test_timeout_error_renders_non_committal_copy_distinct_from_409_and_generic", () => {
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        isTimeout
      />
    );
    const timeoutMessage = screen.getByTestId("delete-error-message").textContent;
    expect(timeoutMessage).toBeTruthy();
    // Non-committal: never claims the delete did NOT happen.
    expect(timeoutMessage).not.toMatch(/no se elimin[oó]/i);
    cleanup();

    const { getByTestId } = render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={409}
      />
    );
    const conflictMessage = getByTestId("delete-error-message").textContent;
    cleanup();

    const { getByTestId: getByTestId2 } = render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        hasError
        errorStatus={500}
      />
    );
    const genericMessage = getByTestId2("delete-error-message").textContent;

    expect(timeoutMessage).not.toBe(conflictMessage);
    expect(timeoutMessage).not.toBe(genericMessage);
  });

  it("test_confirm_button_disabled_while_pending", () => {
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        isPending
      />
    );
    expect(screen.getByRole("button", { name: /eliminando|eliminar/i })).toBeDisabled();
  });

  // FCD-1 (design.md D6) — the header's X currently stays visually enabled
  // while being functionally inert. Any control that LOOKS enabled must BE
  // enabled: while pending it must appear (and be) disabled; once the
  // mutation settles it must be both visibly and functionally enabled again.
  it("test_header_close_control_disabled_while_pending_and_enabled_after_settle", () => {
    const { rerender } = render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        isPending
      />
    );
    expect(screen.getByRole("button", { name: /close/i })).toBeDisabled();

    rerender(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        isPending={false}
      />
    );
    expect(screen.getByRole("button", { name: /close/i })).toBeEnabled();
  });

  // RESIL-106: both footer buttons are disabled while `isPending` — signalling
  // "you cannot cancel now" — but Escape/overlay-click/the header's X button
  // must not be able to discard the in-flight, irreversible delete's outcome.
  it("test_dialog_blocks_dismissal_via_escape_while_pending", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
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
      <DeleteConfirmDialog
        open
        sourceName="smoke-doc"
        onConfirm={vi.fn()}
        onOpenChange={onOpenChange}
      />
    );

    await user.keyboard("{Escape}");

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
