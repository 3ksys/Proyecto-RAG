/**
 * AccessDeniedNotice.tsx — the "no tenés permisos" message of the admin screens.
 *
 * Pure molecule: no hooks, no props. Copy and classes are the EXACT ones the two
 * roles-permissions subpages rendered inline (`roles-permissions/admin/page.tsx` and
 * `roles-permissions/area/[areaId]/page.tsx`, before design D10 of
 * `admin-acceso-completo-y-shell`), so a non-Admin sees the same treatment on all
 * eight admin pages.
 *
 * `min-h-full`, never `min-h-screen`: it renders inside the shell's `<main>`, which is
 * the single scroller and owns the height (`no-viewport-height-in-app-shell-pages`).
 * `py-8` only: the side gutter is the shell's (`no-app-shell-page-gutter`).
 *
 * The third copy (the 403 notice of `/users`) is NOT migrated here — declared debt of
 * the same change, to avoid touching that screen's own 403 handling.
 *
 * Spec: `frontend-app-shell §las-pantallas-de-administracion-son-solo-del-admin`.
 */
export function AccessDeniedNotice() {
  return (
    <main className="flex min-h-full flex-col gap-4 py-8">
      <p
        role="alert"
        className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive"
      >
        No tenés permisos para ver esta sección. Pedile a un administrador que
        te otorgue acceso.
      </p>
    </main>
  );
}
