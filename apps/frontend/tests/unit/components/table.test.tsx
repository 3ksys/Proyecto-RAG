/**
 * table.test.tsx — Strict TDD (RED first).
 *
 * `components/ui/table.tsx` is the FIRST `<table>` primitive in this repo
 * (Figma migration ledger C.1 — the "Gestion de fuentes" table page needs
 * real semantic `<table>`/`<thead>`/`<tbody>` markup; `SourceTableRow`
 * already renders `<tr>`/`<td>` and expects this wrapper to supply them).
 * Minimal, shadcn-shaped: Table/TableHeader/TableBody/TableRow/TableHead —
 * no TableCell/TableFooter/TableCaption, since nothing in this batch
 * consumes them (an unused export here would be exactly the dead-code
 * pattern this ledger already paid for once with SourceCitation).
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { createRef } from "react";
import { Table, TableHeader, TableBody, TableRow, TableHead } from "@/components/ui/table";

describe("Table primitives", () => {
  it("test_table_renders_a_real_table_element_with_thead_and_tbody", () => {
    render(
      <Table data-testid="the-table">
        <TableHeader>
          <TableRow>
            <TableHead>Documento</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <td>Fila 1</td>
          </TableRow>
        </TableBody>
      </Table>
    );

    const table = screen.getByTestId("the-table");
    expect(table.tagName).toBe("TABLE");
    expect(table.querySelector("thead")).not.toBeNull();
    expect(table.querySelector("tbody")).not.toBeNull();
    expect(screen.getByText("Documento").tagName).toBe("TH");
    expect(screen.getByText("Fila 1").tagName).toBe("TD");
  });

  it("test_table_row_renders_a_real_tr_element", () => {
    render(
      <table>
        <tbody>
          <TableRow data-testid="the-row">
            <td>x</td>
          </TableRow>
        </tbody>
      </table>
    );

    expect(screen.getByTestId("the-row").tagName).toBe("TR");
  });

  it("test_table_head_merges_a_caller_supplied_className_with_its_defaults", () => {
    render(
      <table>
        <thead>
          <tr>
            <TableHead className="w-[300px]" data-testid="the-head">
              Proyecto
            </TableHead>
          </tr>
        </thead>
      </table>
    );

    const head = screen.getByTestId("the-head");
    expect(head.tagName).toBe("TH");
    expect(head.className).toContain("w-[300px]");
  });

  it("test_table_forwards_ref_to_the_underlying_table_element", () => {
    const ref = createRef<HTMLTableElement>();
    render(
      <Table ref={ref}>
        <tbody />
      </Table>
    );

    expect(ref.current).toBeInstanceOf(HTMLTableElement);
  });

  it("test_table_body_renders_a_real_tbody_element", () => {
    render(
      <table>
        <TableBody data-testid="the-body">
          <tr>
            <td>x</td>
          </tr>
        </TableBody>
      </table>
    );

    expect(screen.getByTestId("the-body").tagName).toBe("TBODY");
  });
});
