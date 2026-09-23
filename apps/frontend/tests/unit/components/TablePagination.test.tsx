/**
 * TablePagination.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.1. Pure molecule mirroring the Figma "Paginador"
 * component (node 1115:19159): "Rows por pagina" size select, the
 * "N - M de TOTAL" readout, and first/prev/next/last icon buttons — verified
 * against the design context (2 disabled icons at page 1, 2 enabled).
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TablePagination } from "@/components/molecules/TablePagination";

describe("TablePagination — the 'Filas por página' size select", () => {
  it("test_table_pagination_renders_the_rows_por_pagina_label_and_current_size", () => {
    render(
      <TablePagination
        page={1}
        pageCount={5}
        pageSize={4}
        totalItems={20}
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />
    );

    expect(screen.getByText("Filas por página")).toBeInTheDocument();
    expect(screen.getByLabelText(/filas por página/i)).toHaveValue("4");
  });

  it("test_table_pagination_size_select_calls_onPageSizeChange_with_a_number", async () => {
    const user = userEvent.setup();
    const onPageSizeChange = vi.fn();
    render(
      <TablePagination
        page={1}
        pageCount={5}
        pageSize={4}
        totalItems={20}
        onPageChange={vi.fn()}
        onPageSizeChange={onPageSizeChange}
      />
    );

    await user.selectOptions(screen.getByLabelText(/filas por página/i), "10");

    expect(onPageSizeChange).toHaveBeenCalledWith(10);
  });
});

describe("TablePagination — the 'N - M de TOTAL' readout", () => {
  it("test_table_pagination_renders_the_range_label_matching_the_figma_shape", () => {
    render(
      <TablePagination
        page={1}
        pageCount={25}
        pageSize={4}
        totalItems={100}
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />
    );

    expect(screen.getByText("1 - 4 de 100")).toBeInTheDocument();
  });

  it("test_table_pagination_range_label_reflects_a_partial_last_page", () => {
    render(
      <TablePagination
        page={3}
        pageCount={3}
        pageSize={4}
        totalItems={10}
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />
    );

    expect(screen.getByText("9 - 10 de 10")).toBeInTheDocument();
  });
});

describe("TablePagination — navigation buttons (first/prev/next/last)", () => {
  it("test_table_pagination_first_and_prev_are_disabled_on_page_one", () => {
    render(
      <TablePagination
        page={1}
        pageCount={5}
        pageSize={4}
        totalItems={20}
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />
    );

    expect(screen.getByRole("button", { name: /primera página/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /página anterior/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /página siguiente/i })).not.toBeDisabled();
    expect(screen.getByRole("button", { name: /última página/i })).not.toBeDisabled();
  });

  it("test_table_pagination_next_and_last_are_disabled_on_the_last_page", () => {
    render(
      <TablePagination
        page={5}
        pageCount={5}
        pageSize={4}
        totalItems={20}
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />
    );

    expect(screen.getByRole("button", { name: /primera página/i })).not.toBeDisabled();
    expect(screen.getByRole("button", { name: /página anterior/i })).not.toBeDisabled();
    expect(screen.getByRole("button", { name: /página siguiente/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /última página/i })).toBeDisabled();
  });

  it("test_table_pagination_every_button_is_disabled_on_a_single_page_table", () => {
    render(
      <TablePagination
        page={1}
        pageCount={1}
        pageSize={4}
        totalItems={2}
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />
    );

    expect(screen.getByRole("button", { name: /primera página/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /página anterior/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /página siguiente/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /última página/i })).toBeDisabled();
  });

  it("test_table_pagination_next_calls_onPageChange_with_page_plus_one", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    render(
      <TablePagination
        page={2}
        pageCount={5}
        pageSize={4}
        totalItems={20}
        onPageChange={onPageChange}
        onPageSizeChange={vi.fn()}
      />
    );

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    expect(onPageChange).toHaveBeenCalledWith(3);
  });

  it("test_table_pagination_prev_calls_onPageChange_with_page_minus_one", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    render(
      <TablePagination
        page={2}
        pageCount={5}
        pageSize={4}
        totalItems={20}
        onPageChange={onPageChange}
        onPageSizeChange={vi.fn()}
      />
    );

    await user.click(screen.getByRole("button", { name: /página anterior/i }));
    expect(onPageChange).toHaveBeenCalledWith(1);
  });

  it("test_table_pagination_first_calls_onPageChange_with_one", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    render(
      <TablePagination
        page={4}
        pageCount={5}
        pageSize={4}
        totalItems={20}
        onPageChange={onPageChange}
        onPageSizeChange={vi.fn()}
      />
    );

    await user.click(screen.getByRole("button", { name: /primera página/i }));
    expect(onPageChange).toHaveBeenCalledWith(1);
  });

  it("test_table_pagination_last_calls_onPageChange_with_pageCount", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    render(
      <TablePagination
        page={2}
        pageCount={5}
        pageSize={4}
        totalItems={20}
        onPageChange={onPageChange}
        onPageSizeChange={vi.fn()}
      />
    );

    await user.click(screen.getByRole("button", { name: /última página/i }));
    expect(onPageChange).toHaveBeenCalledWith(5);
  });

  it("test_table_pagination_disabled_buttons_have_no_effect_when_clicked: disabled must block activation, not just look dimmed", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    render(
      <TablePagination
        page={1}
        pageCount={5}
        pageSize={4}
        totalItems={20}
        onPageChange={onPageChange}
        onPageSizeChange={vi.fn()}
      />
    );

    await user.click(screen.getByRole("button", { name: /página anterior/i }));
    expect(onPageChange).not.toHaveBeenCalled();
  });
});
