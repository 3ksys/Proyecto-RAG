/**
 * Spinner.tsx — Pure atom component.
 *
 * Accessible loading indicator. role="status" + aria-label for screen readers.
 * Spec: spinner-durante-loading
 */

import { cn } from "@/lib/utils";

interface SpinnerProps {
  label?: string;
  className?: string;
}

/**
 * Spinner — animated loading ring.
 * Pure atom: no side effects, no store reads, no HTTP.
 */
export function Spinner({
  label = "Procesando consulta...",
  className,
}: SpinnerProps) {
  return (
    <span
      role="status"
      aria-label={label}
      className={cn(
        "inline-block h-5 w-5 rounded-full border-2 border-current border-t-transparent animate-spin",
        className
      )}
    />
  );
}
