/**
 * personalProjectHooks.test.ts — Strict TDD (RED first). PR4, frontend.
 *
 * The five `/personal-projects` hooks, in ONE file because the property that
 * matters most is shared between them and only observable across them: EVERY
 * mutation invalidates the SAME root key the list query is stored under, and
 * NONE of them navigates or shows a toast from the hook's own `onSuccess`.
 *
 * THE ROUTE IS `/personal-projects`, NEVER `/collections`
 * -----------------------------------------------------
 * `/collections/{id}` (renamed from `/projects/{id}` by adr-040-rename-restante)
 * already means COLLECTION in this codebase, and not by convention:
 * `_resolve_collection_id` (`api/dependencies/rbac.py`, renamed from
 * `_resolve_project_id`) reads that segment and hands it to
 * `rbac.authorize(collection_id=...)`. The URL assertions below are exact
 * strings for that reason — a hook that drifted to `/collections` would 403
 * systematically and the symptom would be indistinguishable from a
 * permissions problem.
 *
 * THE CACHE KEY IS `["personal-projects"]`, NEVER `["collections"]`
 * ---------------------------------------------------------------
 * `["collections"]` (renamed from `["projects"]`) is `useCollections`' key —
 * collections, with five product call sites. Sharing the root key would make
 * a personal-project mutation refetch the collection list and vice versa,
 * and `CollectionInfo` and a personal project `{id, name}` shared the SAME
 * SHAPE until `has_linked_drive_folder` was added, so the mix-up compiled. The
 * cache-key separation is what this test guards; the type difference is a
 * by-product of another change and could disappear again.
 *
 * WHY `onSuccess` OF THE HOOK CARRIES ONLY `invalidateQueries`
 * -------------------------------------------------------------
 * A hook-level `onSuccess` survives the unmount of the component that called
 * `mutate()` — it belongs to the mutation observer, not to the component. Any
 * navigation or toast placed there fires from a screen the user already left.
 * That exact defect cost this repo a CRITICAL (25.5 min, 198k tokens). The
 * per-call `onSuccess` (the second argument of `mutate`) is the one that dies
 * with the component; component-scoped effects go THERE. The guard for it is
 * `test_hook_onsuccess_does_not_run_component_effects_after_unmount` in
 * `ConversationProjectPickerFlow.test.tsx`, which can observe the unmount.
 *
 * Spec requirement: personal-projects (all five requirements)
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { PersonalProject } from "@/types/api";
import { authStore } from "@/stores/authStore";
import {
  usePersonalProjects,
  PERSONAL_PROJECTS_QUERY_KEY,
} from "@/lib/api/usePersonalProjects";
import { useCreatePersonalProject } from "@/lib/api/useCreatePersonalProject";
import { useUpdatePersonalProject } from "@/lib/api/useUpdatePersonalProject";
import { useDeletePersonalProject } from "@/lib/api/useDeletePersonalProject";
import { useAssignConversationToProject } from "@/lib/api/useAssignConversationToProject";
import { useRemoveConversationFromProject } from "@/lib/api/useRemoveConversationFromProject";

// The class is declared INSIDE the factory, not above it: `vi.mock` is hoisted
// to the top of the module, so a top-level class referenced from the factory is
// still in its temporal dead zone when the factory runs.
vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
  ApiError: class ApiError extends Error {
    status: number;
    detail: string;
    type: string;
    title?: string;
    constructor(status: number, detail = "boom", type = "about:blank", title?: string) {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
      this.status = status;
      this.detail = detail;
      this.type = type;
      this.title = title;
    }
  },
  isTimeoutError: (e: unknown) => (e as { timeout?: boolean } | null)?.timeout === true,
  DEFAULT_TIMEOUT_MS: 10_000,
}));

/** Builds the mocked module's OWN `ApiError`, so `instanceof` matches in the hooks. */
async function apiError(status: number): Promise<Error> {
  const { ApiError } = await import("@/lib/api/client");
  return new ApiError(status, "boom");
}

function makeQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function wrapperFor(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client: queryClient }, children);
  };
}

const PROJECTS: PersonalProject[] = [
  {
    id: "pp-old",
    name: "Onboarding",
    pinned: false,
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "pp-new",
    name: "Migración",
    pinned: true,
    updated_at: "2026-09-01T00:00:00Z",
  },
];

beforeEach(() => {
  vi.clearAllMocks();
  authStore.setState({ accessToken: "tok", claims: null, status: "authed" });
});

// ---------------------------------------------------------------------------
// usePersonalProjects
// ---------------------------------------------------------------------------

describe("usePersonalProjects", () => {
  it("fetches GET /personal-projects and unwraps the `projects` envelope", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ projects: PROJECTS });

    const { result } = renderHook(() => usePersonalProjects(), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiClient).toHaveBeenCalledWith("/personal-projects");
    expect(result.current.data?.map((p) => p.id)).toEqual(["pp-new", "pp-old"]);
  });

  /**
   * The ordering field is load-bearing in the HOOK, not only in the selector:
   * the hook returns the list re-ordered by `updated_at`, so a payload that
   * stopped carrying it (or a hook that stopped reading it) changes what the
   * screen shows. Server order here is deliberately the WRONG one.
   */
  it("returns the list ordered by updated_at even when the server order is wrong", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({
      projects: [PROJECTS[0], PROJECTS[1]],
    });

    const { result } = renderHook(() => usePersonalProjects(), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.map((p) => p.id)).toEqual(["pp-new", "pp-old"]);
  });

  // VACUOUS-GUARD FIX (adr-040-rename-restante): the collision this guards
  // against is with `useCollections`' root key, which this rename moved from
  // `["projects"]` to `["collections"]`. Checking the old literal here would
  // pass no matter what `usePersonalProjects` does, because nothing writes to
  // `["projects"]` any more either way.
  it("is keyed on ['personal-projects'] and never on ['collections']", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ projects: PROJECTS });
    const queryClient = makeQueryClient();

    const { result } = renderHook(() => usePersonalProjects(), {
      wrapper: wrapperFor(queryClient),
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(PERSONAL_PROJECTS_QUERY_KEY).toEqual(["personal-projects"]);
    expect(queryClient.getQueryData(PERSONAL_PROJECTS_QUERY_KEY)).toBeDefined();
    expect(queryClient.getQueryData(["collections"])).toBeUndefined();
  });

  it("does not fetch without a session", async () => {
    const { apiClient } = await import("@/lib/api/client");
    authStore.setState({ accessToken: null, claims: null, status: "anon" });

    renderHook(() => usePersonalProjects(), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    expect(apiClient).not.toHaveBeenCalled();
  });
});

// ---------------------------------------------------------------------------
// useCreatePersonalProject
// ---------------------------------------------------------------------------

describe("useCreatePersonalProject", () => {
  it("POSTs only the name and invalidates the personal-projects key", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(PROJECTS[1]);
    const queryClient = makeQueryClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useCreatePersonalProject(), {
      wrapper: wrapperFor(queryClient),
    });
    await act(async () => {
      await result.current.mutateAsync({ name: "  Migración  " });
    });

    expect(apiClient).toHaveBeenCalledWith("/personal-projects", {
      method: "POST",
      body: JSON.stringify({ name: "Migración" }),
    });
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: PERSONAL_PROJECTS_QUERY_KEY,
    });
  });

  /**
   * The body carries the name and NOTHING else — the requirement is *"Crear un
   * proyecto MUST requerir únicamente un nombre y MUST NOT tener paso de
   * configuración de compartido"*. A field the request cannot express is a
   * sharing path that cannot be opened by accident.
   */
  it("sends a body whose only key is `name`", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(PROJECTS[1]);

    const { result } = renderHook(() => useCreatePersonalProject(), {
      wrapper: wrapperFor(makeQueryClient()),
    });
    await act(async () => {
      await result.current.mutateAsync({ name: "Migración" });
    });

    const body = JSON.parse(
      String((vi.mocked(apiClient).mock.calls[0][1] as { body: string }).body)
    );
    expect(Object.keys(body)).toEqual(["name"]);
  });
});

// ---------------------------------------------------------------------------
// useUpdatePersonalProject — rename AND pin, one write to one row
// ---------------------------------------------------------------------------

describe("useUpdatePersonalProject", () => {
  it("PATCHes `pinned` alone when pinning", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ ...PROJECTS[0], pinned: true });
    const queryClient = makeQueryClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useUpdatePersonalProject(), {
      wrapper: wrapperFor(queryClient),
    });
    await act(async () => {
      await result.current.mutateAsync({ projectId: "pp-old", pinned: true });
    });

    expect(apiClient).toHaveBeenCalledWith("/personal-projects/pp-old", {
      method: "PATCH",
      body: JSON.stringify({ pinned: true }),
    });
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: PERSONAL_PROJECTS_QUERY_KEY,
    });
  });

  /**
   * Triangulation, and the reason `pinned` is sent as a discriminated optional
   * rather than defaulted: `false` is a LEGAL value that must reach the wire,
   * while `undefined` means "not sent". An implementation using a falsy check
   * would silently drop every unpin.
   */
  it("PATCHes `pinned: false` when unpinning instead of dropping the field", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ ...PROJECTS[1], pinned: false });

    const { result } = renderHook(() => useUpdatePersonalProject(), {
      wrapper: wrapperFor(makeQueryClient()),
    });
    await act(async () => {
      await result.current.mutateAsync({ projectId: "pp-new", pinned: false });
    });

    expect(apiClient).toHaveBeenCalledWith("/personal-projects/pp-new", {
      method: "PATCH",
      body: JSON.stringify({ pinned: false }),
    });
  });
});

// ---------------------------------------------------------------------------
// useDeletePersonalProject
// ---------------------------------------------------------------------------

describe("useDeletePersonalProject", () => {
  it("DELETEs the project and invalidates both the projects and the conversations keys", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(undefined);
    const queryClient = makeQueryClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useDeletePersonalProject(), {
      wrapper: wrapperFor(queryClient),
    });
    await act(async () => {
      await result.current.mutateAsync({ projectId: "pp-old" });
    });

    expect(apiClient).toHaveBeenCalledWith("/personal-projects/pp-old", {
      method: "DELETE",
    });
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: PERSONAL_PROJECTS_QUERY_KEY,
    });
    // The conversations return to the general history (`ON DELETE SET NULL`),
    // so the history the sidebar shows is stale until it refetches.
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["conversations"] });
  });

  /**
   * A 404 resolves rather than rejects — the grouping is gone either way, and
   * the second DELETE of an already-deleted project is the SAME outcome the
   * user asked for. Mirrors `useDeleteConversation`'s own documented 404 rule.
   */
  it("treats a 404 as success", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(await apiError(404));

    const { result } = renderHook(() => useDeletePersonalProject(), {
      wrapper: wrapperFor(makeQueryClient()),
    });
    await act(async () => {
      await result.current.mutateAsync({ projectId: "gone" });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
  });

  it("relays any other failure as an error", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(await apiError(500));

    const { result } = renderHook(() => useDeletePersonalProject(), {
      wrapper: wrapperFor(makeQueryClient()),
    });
    await act(async () => {
      await result.current.mutateAsync({ projectId: "pp-old" }).catch(() => undefined);
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as { status?: number } | null)?.status).toBe(500);
  });
});

// ---------------------------------------------------------------------------
// useAssignConversationToProject
// ---------------------------------------------------------------------------

describe("useAssignConversationToProject", () => {
  it("PUTs the membership on /personal-projects/{projectId}/conversations/{conversationId}", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(undefined);
    const queryClient = makeQueryClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useAssignConversationToProject(), {
      wrapper: wrapperFor(queryClient),
    });
    await act(async () => {
      await result.current.mutateAsync({
        projectId: "pp-new",
        conversationId: "conv-1",
      });
    });

    expect(apiClient).toHaveBeenCalledWith(
      "/personal-projects/pp-new/conversations/conv-1",
      { method: "PUT" }
    );
    // The grouping write bumps the project's `updated_at`, which is the list's
    // ordering field — so the projects list is stale, not only the history.
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: PERSONAL_PROJECTS_QUERY_KEY,
    });
  });

  it("relays a 404 as an error instead of swallowing it", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(await apiError(404));

    const { result } = renderHook(() => useAssignConversationToProject(), {
      wrapper: wrapperFor(makeQueryClient()),
    });
    await act(async () => {
      await result.current
        .mutateAsync({ projectId: "nope", conversationId: "conv-1" })
        .catch(() => undefined);
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
  });
});

// ---------------------------------------------------------------------------
// useRemoveConversationFromProject — UC-P3
// ---------------------------------------------------------------------------

describe("useRemoveConversationFromProject", () => {
  it("DELETEs the membership on /personal-projects/{projectId}/conversations/{conversationId}", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(undefined);
    const queryClient = makeQueryClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useRemoveConversationFromProject(), {
      wrapper: wrapperFor(queryClient),
    });
    await act(async () => {
      await result.current.mutateAsync({
        projectId: "pp-new",
        conversationId: "conv-1",
      });
    });

    // The exact URL, for the same reason as every other hook in this file: the
    // `/collections` prefix means COLLECTION, so a drift would 403 systematically
    // and read as a permissions problem.
    expect(apiClient).toHaveBeenCalledWith(
      "/personal-projects/pp-new/conversations/conv-1",
      { method: "DELETE" }
    );
    // BOTH keys, and the second one is the load-bearing half of UC-P3: the row
    // stays in the history with `project_id: null`, and until the history is
    // refetched the row keeps offering a remove that would now 404.
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: PERSONAL_PROJECTS_QUERY_KEY,
    });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["conversations"] });
  });

  it("relays a 404 as an error instead of swallowing it", async () => {
    // NOT symmetric with `useDeletePersonalProject`, which treats 404 as
    // success. There, "the project you deleted is already gone" IS the outcome
    // the user wanted. Here a 404 means the UNGROUPING DID NOT HAPPEN — the
    // pair did not resolve — and the caller has to say so.
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(await apiError(404));

    const { result } = renderHook(() => useRemoveConversationFromProject(), {
      wrapper: wrapperFor(makeQueryClient()),
    });
    await act(async () => {
      await result.current
        .mutateAsync({ projectId: "nope", conversationId: "conv-1" })
        .catch(() => undefined);
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
  });
});
