/**
 * logout-page-broadcast.test.tsx — a FULL-PAGE load of /logout tells the other tabs.
 *
 * Spec (frontend-auth delta, sesion-multipestana-y-proyectos-admin):
 *   logout-limpia-token-y-revoca-sesion — "la limpieza local (3) y el aviso (4) MUST
 *   ocurrir siempre"; and the declared gap (design V11): a tab that opens /logout with no
 *   token cannot revoke, but it DOES notify.
 *
 * Why this file exists (4R finding RELIABILITY-001): on a full load of /logout the page's
 * mount effect runs BEFORE the effect of its parent `Providers` (React runs passive
 * effects child first), so `logout()` → `broadcastLogout()` ran while the handoff had not
 * started yet and there was no channel to post on. The notice was silently dropped.
 * `sessionHandoff.test.ts` could not see it: it calls `broadcastLogout()` directly,
 * never in the order the real tree produces.
 *
 * So this renders the REAL `Providers` around the REAL `LogoutPage`, with the real
 * `oidc.ts::logout` and the real handoff module. Only the network (`fetch`), the router
 * and the global `BroadcastChannel` are replaced. The fake bus behaves like the browser
 * in the three ways that matter here: a message reaches every OTHER open channel of the
 * same name, delivery is asynchronous, and closing the SENDER right after posting does
 * not cancel a message already posted (the destinations are fixed at post time).
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, waitFor, act } from "@testing-library/react";
import Providers from "@/app/providers";
import LogoutPage from "@/app/(auth)/logout/page";
import { authStore } from "@/stores/authStore";
import { HANDOFF_CHANNEL_NAME } from "@/lib/auth/sessionHandoff";

const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
}));

class FakeBusChannel {
  static open = new Set<FakeBusChannel>();
  static instances: FakeBusChannel[] = [];
  onmessage: ((event: MessageEvent) => void) | null = null;
  closed = false;

  constructor(public name: string) {
    FakeBusChannel.open.add(this);
    FakeBusChannel.instances.push(this);
  }

  postMessage(message: unknown): void {
    if (this.closed) throw new Error("InvalidStateError: posted on a closed channel");
    const data: unknown = structuredClone(message);
    const destinations = Array.from(FakeBusChannel.open).filter(
      (other) => other !== this && other.name === this.name,
    );
    for (const other of destinations) {
      queueMicrotask(() => {
        if (!other.closed) other.onmessage?.({ data } as MessageEvent);
      });
    }
  }

  close(): void {
    this.closed = true;
    FakeBusChannel.open.delete(this);
  }
}

const savedIssuer = process.env.NEXT_PUBLIC_OIDC_ISSUER;
let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  FakeBusChannel.open.clear();
  FakeBusChannel.instances = [];
  vi.stubGlobal("BroadcastChannel", FakeBusChannel);
  fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 204, json: async () => ({}) });
  vi.stubGlobal("fetch", fetchMock);
  // Google/production: logout() never awaits the revoke nor attempts signoutRedirect.
  delete process.env.NEXT_PUBLIC_OIDC_ISSUER;
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  replaceMock.mockClear();
  window.history.pushState({}, "", "/logout");
});

afterEach(() => {
  window.history.pushState({}, "", "/");
  if (savedIssuer === undefined) delete process.env.NEXT_PUBLIC_OIDC_ISSUER;
  else process.env.NEXT_PUBLIC_OIDC_ISSUER = savedIssuer;
  vi.unstubAllGlobals();
});

describe("a full-page load of /logout", () => {
  it("test_full_load_of_logout_page_broadcasts_logout_to_other_tabs_exactly_once", async () => {
    // Another tab of the origin, already listening (tab A).
    const otherTab = new FakeBusChannel(HANDOFF_CHANNEL_NAME);
    const received: unknown[] = [];
    otherTab.onmessage = (event) => received.push(event.data);

    const view = render(
      <Providers locale="es" messages={{}}>
        <LogoutPage />
      </Providers>,
    );

    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/login"));
    // Let every queued delivery land.
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    // Exactly ONE notice, and nothing else: /logout never asks for a session.
    expect(received).toEqual([{ v: 1, type: "logout" }]);
    expect(authStore.getState().status).toBe("anon");
    // No token in this tab (design V11): nothing to revoke, so no network call.
    expect(fetchMock).not.toHaveBeenCalled();

    view.unmount();
    otherTab.close();
  });
});
