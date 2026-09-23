"use client";

import type { ReactNode } from "react";
import { useAuth } from "@/lib/auth/useAuth";
import { isAdminSubject } from "@/lib/auth/useCan";
import { AccessDeniedNotice } from "@/components/molecules/AccessDeniedNotice";

/**
 * AdminSubjectGate.tsx — the single route gate of the eight admin pages
 * (design D10 of `admin-acceso-completo-y-shell`).
 *
 * | `claims`            | render                 |
 * |---------------------|------------------------|
 * | `null`              | nothing                |
 * | resolved, not Admin | `<AccessDeniedNotice/>`|
 * | resolved, Admin     | `children`             |
 *
 * THE GATE MOUNTS THE CONTENT, IT DOES NOT HIDE IT. Every data hook of a page lives
 * BELOW this component, so for a non-Admin there is no observer at all: no initial
 * request, no polling, no refresh button. An `enabled: isAdmin` per query would leave
 * every new query at the mercy of someone remembering to add it.
 *
 * The criterion is the SUBJECT SHAPE resolved by `/me` (`isAdminSubject`): ONE rule for
 * the five admin screens, instead of one named permission per screen. Where a screen
 * does have an admin key (`/areas`, `/users`, `/roles-permissions`), the two rules agree
 * for every Member (admin keys are never granted to one) and for an Admin holding the
 * key. They differ only for an Admin who unchecked that key via `PUT /admin/permissions`:
 * this gate lets them in and the page's `require_org` 403 handling takes over (the
 * backend still decides the data). The strict reason (a named-permission gate is not
 * possible at all) holds only for `/sources` and `/drive-sync-log`: no admin key names
 * them, and the Admin never holds the platform keys, so such a gate would lock the
 * Admin out too.
 *
 * `claims === null` renders nothing. Inside the shell that state is unreachable —
 * `AuthGuard` only renders it once `status === 'authed'`, and `claims` and `status`
 * are written in the same `set()` — so this is defence in depth, not a loading state;
 * the visible spinner is `AuthGuard`'s.
 *
 * The gate decides WHO MAY ENTER the screen; the admin permissions still decide what
 * the Admin may do inside it (a 403 from `require_org` keeps its existing handling).
 *
 * Unmounting mid-flight: the gate only switches when `claims` changes (logout, or `/me`
 * re-resolving to another subject). A hook-level TanStack `onSuccess` survives the
 * unmount, so it matters what those callbacks do. Verified for every mutation hook the
 * eight pages mount (`useCreateUser`, `useAssignUserSubject`, `useCreateArea`,
 * `useCreateSubarea`, `useLinkFolder`, `usePutContentAccess`,
 * `usePutLevelPlatformPermissions`, `useAdminPermissions`, `useUploadSource`,
 * `useDeleteSource`): their hook-level `onSuccess`/`onError` only invalidate query
 * keys — no component state, no navigation, no toast. Invalidating after the unmount
 * is harmless; for `/sources` and `/drive-sync-log` the `QueryClient` itself lives
 * below the gate and goes away with the content.
 *
 * Spec: `frontend-app-shell §las-pantallas-de-administracion-son-solo-del-admin`,
 *       `sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`,
 *       `drive-sync-event-log §la-pantalla-de-sincronizacion-es-solo-del-admin`.
 */
export function AdminSubjectGate({ children }: { children: ReactNode }) {
  const { claims } = useAuth();

  if (claims === null) return null;
  if (!isAdminSubject(claims)) return <AccessDeniedNotice />;
  return <>{children}</>;
}
