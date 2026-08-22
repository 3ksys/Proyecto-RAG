/**
 * text-field.tsx — TextField primitive, adoption DEFERRED.
 *
 * Built from scratch (no Radix counterpart exists for a plain text field) after
 * Figma's `Text field` structure (`1873:18829`): label → content (label text + input)
 * → optional trailing icon → optional supporting text below.
 *
 * Adoption is DEFERRED for most call sites. `ChatComposer.tsx` adopted it in Fase 4
 * (WU-5, D5) via the `labelHidden` prop below; figma-conversation-chrome (slice a, unit
 * 10) adopted it a second time, in `ConversationTitleClient.tsx`'s inline rename input.
 * `CreateSourceForm` and `SourceConfigFields` remain hand-rolled — see
 * `tests/unit/components/text-field.test.tsx` for the guard that keeps it that way.
 * (`DocumentsSidebar`/`DocSearchInput` also stayed deferred, but stopped counting once
 * D1 deleted both outright in Fase 8/WU-8. VER-009: `ChatPanel` was never a genuine
 * entry on this list — its own input has always lived in `ChatComposer.tsx` — so the
 * earlier claim that it "remained hand-rolled" here was stale from the start; removed.)
 *
 * Spec requirement: textfield-primitive-lands-adoption-deferred (MODIFIED),
 *                   textfield-supports-visually-hidden-label
 * Design: design.md Decision 2, Decision 8
 */

import * as React from "react";

import { cn } from "@/lib/utils";

export interface TextFieldProps
  extends Omit<React.InputHTMLAttributes<HTMLInputElement>, "size"> {
  /** Visible label, also used as the accessible name via `htmlFor`. */
  label: string;
  /** Optional trailing icon (e.g. from lucide-react). Purely decorative. */
  trailingIcon?: React.ReactNode;
  /** Optional supporting text rendered below the field, wired via `aria-describedby`. */
  supportingText?: string;
  /** Marks the field as invalid — sets `aria-invalid` and an error border. */
  invalid?: boolean;
  /** className applied to the outer wrapper (label + input + supporting text). */
  containerClassName?: string;
  /**
   * Visually hides the label (`sr-only`) while preserving the accessible name via
   * `htmlFor`. Default behaviour (label always visible) is unchanged when omitted.
   *
   * Spec: textfield-supports-visually-hidden-label
   */
  labelHidden?: boolean;
}

export const TextField = React.forwardRef<HTMLInputElement, TextFieldProps>(
  function TextField(
    {
      label,
      trailingIcon,
      supportingText,
      invalid = false,
      id,
      className,
      containerClassName,
      labelHidden = false,
      ...inputProps
    },
    ref
  ) {
    const generatedId = React.useId();
    const inputId = id ?? `text-field-${generatedId}`;
    const supportingTextId = supportingText
      ? `${inputId}-supporting-text`
      : undefined;

    return (
      <div className={cn("flex flex-col gap-1", containerClassName)}>
        <label
          htmlFor={inputId}
          className={cn(
            "text-sm font-medium text-foreground",
            labelHidden && "sr-only"
          )}
        >
          {label}
        </label>
        <div className="relative flex items-center">
          <input
            ref={ref}
            id={inputId}
            aria-invalid={invalid ? "true" : undefined}
            aria-describedby={supportingTextId}
            className={cn(
              "block w-full rounded-m3-xl border border-input bg-background px-3 py-2 text-sm text-foreground shadow-sm focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring",
              trailingIcon && "pr-9",
              invalid &&
                "border-destructive focus:border-destructive focus:ring-destructive",
              className
            )}
            {...inputProps}
          />
          {trailingIcon && (
            <span className="pointer-events-none absolute right-3 flex items-center text-muted-foreground">
              {trailingIcon}
            </span>
          )}
        </div>
        {supportingText && (
          <p id={supportingTextId} className="text-xs text-muted-foreground">
            {supportingText}
          </p>
        )}
      </div>
    );
  }
);
