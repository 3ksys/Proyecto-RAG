/**
 * table.tsx — Table primitive, first `<table>` in this repo.
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page"). The Figma export
 * (like every Figma export in this codebase) renders the table as nested
 * `<div>`s; this primitive supplies the REAL semantic markup instead
 * (`<table>`/`<thead>`/`<tbody>`/`<tr>`/`<th>`), which `SourceTableRow`
 * (ledger C.2) already assumes as its wrapper.
 *
 * Deliberately minimal: only the 5 pieces this batch actually consumes
 * (Table, TableHeader, TableBody, TableRow, TableHead). No
 * TableCell/TableFooter/TableCaption — `SourceTableRow` renders its own
 * `<td>`s directly, and nothing here needs a footer or caption. Adding an
 * unconsumed export would be exactly the dead-code pattern this ledger
 * already paid for once with SourceCitation.
 */

import * as React from "react";

import { cn } from "@/lib/utils";

const Table = React.forwardRef<HTMLTableElement, React.TableHTMLAttributes<HTMLTableElement>>(
  ({ className, ...props }, ref) => (
    <div className="relative w-full overflow-auto">
      <table ref={ref} className={cn("w-full caption-bottom text-sm", className)} {...props} />
    </div>
  )
);
Table.displayName = "Table";

const TableHeader = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <thead ref={ref} className={cn(className)} {...props} />
));
TableHeader.displayName = "TableHeader";

const TableBody = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => <tbody ref={ref} className={cn(className)} {...props} />);
TableBody.displayName = "TableBody";

const TableRow = React.forwardRef<HTMLTableRowElement, React.HTMLAttributes<HTMLTableRowElement>>(
  ({ className, ...props }, ref) => <tr ref={ref} className={cn(className)} {...props} />
);
TableRow.displayName = "TableRow";

const TableHead = React.forwardRef<
  HTMLTableCellElement,
  React.ThHTMLAttributes<HTMLTableCellElement>
>(({ className, ...props }, ref) => (
  <th ref={ref} className={cn("align-middle font-medium text-foreground", className)} {...props} />
));
TableHead.displayName = "TableHead";

export { Table, TableHeader, TableBody, TableRow, TableHead };
