# Exploration: sesion-multipestana-y-proyectos-admin (lane GRANDE)

> Mirror of Engram `sdd/sesion-multipestana-y-proyectos-admin/explore` (observation #2999,
> 2026-10-05). Engram is the primary copy; this file is a non-authoritative mirror.

## D1 — cross-tab session handoff over BroadcastChannel

### Current state

- Token = backend-issued session JWT from `POST /auth/session` (`oidc.ts:462-491`), TTL 8h
  (`settings.py:210`). Carries only iss/aud/sub/jti/iat/exp; permissions come from `GET /me` in
  `setSession`.
- `authStore.ts`: `setSession` writes sessionStorage + memory (228-229), exp check at 215-218 (the
  spec cites 207-214: drifted), `clear()` 372-375, module-level eager rehydrate 424-426.
  `providers.tsx:66-88` rehydrates a second time.
- `AuthStatus` `'authenticating'` exists (`authStore.ts:65`) but NOTHING in prod code sets it;
  `AuthGuard.tsx:35-48` redirects on `'anon'` after `setTimeout 0`; spinner on
  authenticating/resolving (`:57`). So the handoff wait can reuse `'authenticating'` with no
  AuthGuard change.
- `clear()` callers: setSession failures (authStore 191/206/216/244/291), 401 (`client.ts:243`),
  logout (`oidc.ts:520`), callback failures (`oidc.ts:391/409/426`), self-demotion
  (`useSetAdminRole.ts:56`). No cross-tab propagation today; no BroadcastChannel anywhere.
- Dev auto-login: `login/page.tsx:63-78`; per-tab `_devRefreshToken` + timer (`oidc.ts:231-356`);
  401 dev retry `client.ts:223`.

### Recommended

`authHandoff` module in `lib/auth`. At module load, if no sessionStorage token and
BroadcastChannel exists: set status `'authenticating'`, post `{type:'session-request', nonce}`,
wait bounded (~300-500 ms); first reply matching nonce -> `setSession(token)` (re-validates exp +
`GET /me`, writes this tab's sessionStorage); timeout -> CAS `clear` only if still
`'authenticating'`. Responders answer only when `status==='authed'` and exp in future (with
margin); never send dev refresh token. Explicit `logout()` broadcasts `{type:'logout'}` -> other
tabs `clear()`; 401/setSession-failure clears stay local. Same-origin is inherent to
BroadcastChannel; validate message shape, ignore replies when status no longer
`'authenticating'` (callback race).

### Specs

- MODIFY `frontend-auth`: `token-en-memoria-nunca-localStorage` (321-376),
  `auth-guard-redirige-no-autenticados` (535-566), `logout-limpia-token-y-revoca-sesion` (466-531).
- MODIFY `frontend-e2e`: protected route without token (316-331) — GIVEN must add "no other open
  tab".
- ADD: session handoff requirement.
- Unchanged but re-read: un-401 (969-1009), dev-auto-login (944-965), token-nunca-en-localstorage
  e2e (352-374), login-programatico (173-189).
- Grep counts: frontend-auth 41, frontend-e2e 23; other 9 files' hits are unrelated
  tab-URL/selection-store text.

### Tests

`vi.mock` of authStore/oidc in login-page, useAuth, providers, client, logout-page tests;
sessionStorage in 30 test files / 122 hits (authStore.test 17, oidc 7, pkce 7, e2e
`helpers/auth.ts` 14, token-storage.spec 8). Risk: a module-level handoff fires at import in every
vitest file without a seeded token.

## D2 — Admin can create personal projects

- `POST /personal-projects` uses `require_scope("crear_proyectos")` (`personal_projects.py:230`);
  the other 6 routes use `require_scope()` (no permission) -> Admin already passes
  list/get/patch/delete/attach/detach. RLS two-axis (`org_id`, `owner_user_id=app.current_user_id`)
  in migration `20260904_0001:137-138, 206-208` — Admin sub/org satisfy it.
- `authorize_scope` (`rbac.py:388-394`) -> `is_permission_granted` (`access_resolution.py:257`)
  returns false for Admin on platform keys.
- PRECEDENT: `conversations.py:355-381` `_can_view_usage = profile.is_admin or
  is_permission_granted('ver_consumo')` — route-local admin exception, explicitly "does not
  generalize".
- Frontend: `canDo` (`useCan.ts:99-106`) returns `!isAdmin` for platform keys;
  `PersonalProjectsPanel.tsx:54,162`; empty-state copy `:194`; `ConversationProjectPickerMenu.tsx:73`.
- UC-R2b admin-permissions screen EXISTS: `PUT/GET /admin/permissions` (`roles_permissions.py:477,
  621`), `AdminPermissionsRequest extra=forbid`; `access_resolution.py:229-246` docstring claims it
  does not exist (stale).
- Option (a) route-local admin override (backend + frontend): no migration; rbac-authorization
  disjoint-subjects scenario intact. Option (b) new 7th admin key default on: needs data migration
  (backfill admin rows per org; no DDL since `permission_key` has no CHECK), schema/FE type
  changes, "6 admin perms" counts across specs/tests.
- Specs to MODIFY: `personal-projects` §`crear-proyecto-nace-personal-y-esta-gateado-por-permiso`
  (155-175). Under (b) also rbac-authorization (113-156), frontend-auth use-can (1013-1076),
  api-endpoints admin-permissions.
- No test asserts Admin 403 on `POST /personal-projects`; docstrings to update:
  `test_personal_projects_endpoints.py:40-42`, `test_require_dependency.py:2129-2140`,
  `personal_projects.py:40-43`. Add positive Admin test.
- Recommendation: (a). Open product question: should Admin's create ability be toggleable in
  UC-R2b (b) or unconditional (a)? — **Resolved by the user 2026-10-05: (a), unconditional.**
