import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Utility function to merge Tailwind CSS class names.
 * Used by shadcn/ui components throughout the application.
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
