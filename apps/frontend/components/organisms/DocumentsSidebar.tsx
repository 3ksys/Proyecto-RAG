/**
 * DocumentsSidebar.tsx — Organism component.
 *
 * Tasks: T3-05/06 (two-pane layout sidebar)
 * Spec: R-DS-01 through R-DS-08
 *
 * The persistent left rail on the /chat page. Reuses useSources + DocSearchInput +
 * SourceFilterChips. Renders:
 *   - Header: "Fuentes (N)" + "+ Agregar" button
 *   - DocSearchInput: client-side filter by name
 *   - SourceFilterChips: filter by SourceType
 *   - Groups:
 *       "EN CONTEXTO DE LA RESPUESTA" — sources whose name matches a basename in contextSourceUrls
 *       "TODA LA BASE" — everything else
 *   - States: loading, error, no-project, empty
 *
 * READ-ONLY: no grounding-scope checkboxes (deferred feature).
 *
 * ORGANISM: uses useSources hook.
 */

"use client";

import { useState, useMemo } from "react";
import { useSources } from "@/lib/api/useSources";
import { DocSearchInput } from "@/components/molecules/DocSearchInput";
import { SourceFilterChips } from "@/components/molecules/SourceFilterChips";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { deriveSourceTitle } from "@/lib/citations";
import type { SourceSummary, SourceType } from "@/types/api";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

interface DocumentsSidebarProps {
  projectId: string | null | undefined;
  /** source_url strings from the latest answer's sources — used to group context docs */
  contextSourceUrls: string[];
}

// ---------------------------------------------------------------------------
// Status dot
// ---------------------------------------------------------------------------

type StatusDotVariant = "success" | "warning" | "danger" | "muted";

function getStatusDotVariant(status: SourceSummary["status"]): StatusDotVariant {
  switch (status) {
    case "completed":
      return "success";
    case "failed":
      return "danger";
    case "processing":
      return "warning";
    case "queued":
    case "pending_transcription":
      return "muted";
  }
}

const DOT_CLASSES: Record<StatusDotVariant, string> = {
  success: "bg-success",
  danger: "bg-danger",
  warning: "bg-warning",
  muted: "bg-muted-foreground",
};

// ---------------------------------------------------------------------------
// Type badge label
// ---------------------------------------------------------------------------

const TYPE_LABELS: Record<SourceType, string> = {
  google_drive: "GD",
  openproject: "OP",
  transcript: "TR",
  video: "VD",
  manual: "MN",
};

// ---------------------------------------------------------------------------
// SourceRow — internal pure row
// ---------------------------------------------------------------------------

interface SourceRowProps {
  source: SourceSummary;
}

function SourceRow({ source }: SourceRowProps) {
  const dotVariant = getStatusDotVariant(source.status);

  return (
    <li className="flex items-center gap-2 rounded-md px-2 py-2 text-sm hover:bg-muted/60 transition-colors">
      {/* Type badge */}
      <span className="shrink-0 rounded px-1.5 py-0.5 text-[10px] font-mono font-semibold bg-primary/10 text-primary">
        {TYPE_LABELS[source.type]}
      </span>

      {/* Name */}
      <span className="flex-1 truncate text-foreground font-medium">
        {source.name}
      </span>

      {/* Status dot */}
      <span
        title={source.status}
        className={cn("shrink-0 h-2 w-2 rounded-full", DOT_CLASSES[dotVariant])}
      />
    </li>
  );
}

// ---------------------------------------------------------------------------
// Group section
// ---------------------------------------------------------------------------

interface GroupSectionProps {
  label: string;
  sources: SourceSummary[];
}

function GroupSection({ label, sources }: GroupSectionProps) {
  if (sources.length === 0) return null;

  return (
    <div className="flex flex-col gap-1">
      <span className="px-2 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {label}
      </span>
      <ul className="flex flex-col">
        {sources.map((source) => (
          <SourceRow key={`${source.name}-${source.type}`} source={source} />
        ))}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------------------
// DocumentsSidebar — exported organism
// ---------------------------------------------------------------------------

/**
 * DocumentsSidebar — organism.
 * Fetches sources, applies client-side search + type filter,
 * and groups them into context vs. whole-base sections.
 */
export function DocumentsSidebar({
  projectId,
  contextSourceUrls,
}: DocumentsSidebarProps) {
  const [search, setSearch] = useState("");
  const [activeType, setActiveType] = useState<SourceType | null>(null);

  const { data, isLoading, isError, isSuccess } = useSources(projectId);

  // Derive the set of basenames from contextSourceUrls for grouping
  const contextBasenames = useMemo(
    () => new Set(contextSourceUrls.map((url) => deriveSourceTitle(url))),
    [contextSourceUrls]
  );

  // Compute available types from current data (for chips)
  const availableTypes = useMemo<SourceType[]>(() => {
    if (!data || data.length === 0) return [];
    const types = new Set<SourceType>(data.map((s) => s.type));
    return Array.from(types);
  }, [data]);

  // Apply filters
  const filtered = useMemo<SourceSummary[]>(() => {
    if (!data) return [];
    return data.filter((source) => {
      const matchesSearch =
        search.trim() === "" ||
        source.name.toLowerCase().includes(search.toLowerCase());
      const matchesType = activeType === null || source.type === activeType;
      return matchesSearch && matchesType;
    });
  }, [data, search, activeType]);

  // Partition into context vs. whole base
  const contextSources = useMemo(
    () => filtered.filter((s) => contextBasenames.has(s.name)),
    [filtered, contextBasenames]
  );
  const baseSources = useMemo(
    () => filtered.filter((s) => !contextBasenames.has(s.name)),
    [filtered, contextBasenames]
  );

  // Count for header: total unfiltered count when data is ready
  const totalCount = data?.length ?? 0;

  // ---------------------------------------------------------------------------
  // States
  // ---------------------------------------------------------------------------

  // No project
  if (!projectId) {
    return (
      <aside
        data-testid="documents-sidebar"
        className="flex h-full flex-col gap-3 rounded-lg border border-dashed border-border p-4"
      >
        <SidebarHeader count={0} />
        <div className="flex flex-1 items-center justify-center text-sm text-muted-foreground">
          Seleccioná un proyecto para ver sus fuentes.
        </div>
      </aside>
    );
  }

  // Loading
  if (isLoading) {
    return (
      <aside
        data-testid="documents-sidebar"
        className="flex h-full flex-col gap-3 rounded-lg border border-border p-4"
      >
        <SidebarHeader count={0} />
        <div data-testid="sources-loading" className="flex flex-col gap-2">
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-8 w-3/4" />
          <Skeleton className="h-8 w-5/6" />
        </div>
      </aside>
    );
  }

  // Error
  if (isError) {
    return (
      <aside
        data-testid="documents-sidebar"
        className="flex h-full flex-col gap-3 rounded-lg border border-danger/30 p-4"
      >
        <SidebarHeader count={0} />
        <div className="flex flex-1 items-center justify-center text-sm text-danger">
          Error al cargar las fuentes. Intentá de nuevo más tarde.
        </div>
      </aside>
    );
  }

  // Empty
  if (isSuccess && data !== undefined && data.length === 0) {
    return (
      <aside
        data-testid="documents-sidebar"
        className="flex h-full flex-col gap-3 rounded-lg border border-dashed border-border p-4"
      >
        <SidebarHeader count={0} />
        <div className="flex flex-1 items-center justify-center text-sm text-muted-foreground">
          No hay fuentes ingresadas aún para este proyecto.
        </div>
      </aside>
    );
  }

  // Data
  return (
    <aside
      data-testid="documents-sidebar"
      className="flex h-full flex-col gap-3 rounded-lg border border-border bg-card p-4"
    >
      <SidebarHeader count={totalCount} />

      {/* Search */}
      <DocSearchInput value={search} onChange={setSearch} />

      {/* Type filter */}
      {availableTypes.length > 0 && (
        <SourceFilterChips
          availableTypes={availableTypes}
          activeType={activeType}
          onSelect={setActiveType}
        />
      )}

      {/* Grouped list */}
      <div className="flex flex-1 flex-col gap-3 overflow-y-auto">
        {contextSourceUrls.length > 0 ? (
          <>
            {/* Context group — only shown when there are context URLs */}
            <GroupSection
              label="EN CONTEXTO DE LA RESPUESTA"
              sources={contextSources}
            />
            {/* Whole base group */}
            <GroupSection label="TODA LA BASE" sources={baseSources} />
          </>
        ) : (
          /* No context URLs — flat list, no group headers */
          <ul className="flex flex-col">
            {filtered.map((source) => (
              <SourceRow key={`${source.name}-${source.type}`} source={source} />
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}

// ---------------------------------------------------------------------------
// SidebarHeader — internal sub-component
// ---------------------------------------------------------------------------

interface SidebarHeaderProps {
  count: number;
}

function SidebarHeader({ count }: SidebarHeaderProps) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-sm font-semibold text-foreground">
        Fuentes {count > 0 ? `(${count})` : ""}
      </span>
      <button
        type="button"
        className="rounded-md px-2 py-1 text-xs font-medium text-primary hover:bg-primary/10 transition-colors"
        aria-label="Agregar fuente"
      >
        + Agregar
      </button>
    </div>
  );
}
