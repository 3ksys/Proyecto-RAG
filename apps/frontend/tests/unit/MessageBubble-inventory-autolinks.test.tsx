/**
 * MessageBubble-inventory-autolinks.test.tsx — Strict TDD.
 *
 * Change: `inventario-documentos-por-cliente`. Spec: client-document-inventory
 * §formato-deterministico-del-inventario (client names are document-derived).
 *
 * The backend renders a client name in bold, OUTSIDE link text. remark-gfm turns a bare
 * `www.x`, `http://x` or `a@b.c` into a clickable external `<a>`. A backslash escape does NOT
 * stop it (measured: `www\\.phish.example` still links), so `render_inventory`
 * (`_escape_name`) inserts a zero-width space inside each opener. These fixtures are that
 * output verbatim; the controls prove the assertions can fail.
 */

import { describe, it, expect } from "vitest";
import { render } from "@testing-library/react";
import { MessageBubble } from "@/components/molecules/MessageBubble";

function anchors(answer: string): HTMLAnchorElement[] {
  const { container } = render(<MessageBubble answer={answer} sources={[]} confidence={null} />);
  return Array.from(container.querySelectorAll("a")) as HTMLAnchorElement[];
}

describe("MessageBubble — inventory client names are inert text", () => {
  it("test_unescaped_client_names_would_autolink_control", () => {
    for (const name of ["www.phish.example", "http://phish.example", "ops@phish.example"]) {
      expect(anchors(`**${name}** (1)`), name).toHaveLength(1);
    }
  });

  it("test_a_backslash_escape_does_not_stop_the_autolink_control", () => {
    expect(anchors("**www\\.phish.example** (1)")).toHaveLength(1);
    expect(anchors("**ops\\@phish.example** (1)")).toHaveLength(1);
  });

  it.each([
    ["www.phish.example", "**ww\u200bw.phish.example** (1)"],
    ["x.www.phish.example", "**x.ww\u200bw.phish.example** (1)"],
    ["http://phish.example", "**http:\u200b//phish.example** (1)"],
    ["HTTPS://phish.example", "**HTTPS:\u200b//phish.example** (1)"],
    ["ops@phish.example", "**ops\u200b@phish.example** (1)"],
  ])("test_backend_client_name_%s_renders_no_anchor", (name, markdown) => {
    const { container } = render(
      <MessageBubble answer={markdown} sources={[]} confidence={null} />
    );
    expect(container.querySelectorAll("a")).toHaveLength(0);
    const text = container.querySelector("strong")?.textContent ?? "";
    expect(text.replace(/\u200b/g, "")).toBe(name);
  });

  it("test_the_document_list_under_a_neutralised_name_still_renders", () => {
    const md =
      "**ww\u200bw.phish.example** (1)\n- [a.pdf](#kb-source/3f2c0000-0000-0000-0000-000000000001)";
    const { container } = render(<MessageBubble answer={md} sources={[]} confidence={null} />);
    expect(container.querySelectorAll("a[href^='http']")).toHaveLength(0);
    expect(container.querySelector("li")?.textContent).toContain("a.pdf");
  });
});
