# Proposal: Self-Service Tekiio Provisioning

Anyone with a Tekiio Workspace account signs in and reads what is currently loaded, without an admin pre-creating them. Two auth/migration debts ride along in the same cycle.

## Intent

Entry today requires an admin to pre-create a `users` row that the person then activates on first login. That gate is **administrative cost, not security**: the Workspace domain (`hd`) and `email_verified` are already cryptographically enforced *before* identity resolution runs (`oidc_adapter.py:398-461`). The IdP already answers "does this person belong to Tekiio".

Pieces 2 and 3 are bundled because they need the same migration/auth lane (`CLAUDE.md`: *"Agrupar en UN ciclo lo que exige carril Grande"*):

| Debt | Today | Why now |
|---|---|---|
| `display_name` | Not in `mobeats_identity`'s column GRANT (`20260824_0002:314`), so the greeting shows an email local part | Needs an additive column-GRANT migration; deferred from the previous change for exactly this reason |
| RS256 rotation | One key, no `kid`; rotating invalidates every live session (`40-external-secret-app.yaml:28-34` says so verbatim) | Piece 1 multiplies the user base, so the blast radius grows *because of* this change |

## Declared invariant — read before ingesting anything

**The org-wide default grant is safe ONLY while no collection holds restricted content.**

There is no `public` / `visibility` / `sensitivity` concept in the schema. A `viewer` grant at `scope_type='org'` expands **dynamically** to every collection that exists (`identity_adapter.py:66-74`), and `viewer` is `{Action.READ}` (`rbac.py:30`). If sensitive material is ingested into the *current* structure before the areas/sources/sensitivity model lands, every self-provisioned user reads it from their first request, with no signal and no audit trail distinguishing them.

The default role is **provisional by explicit product decision**. Narrowing it is the next cycle's work. This proposal's job is to make sure that narrowing is *findable* (see Decision A).

## Scope

### In Scope

1. **Self-service provisioning** on first successful login: INSERT `users` + one default `role_grants` row, inside the login transaction.
2. **`users.display_name` in `GET /me`** — additive `GRANT SELECT (display_name)` migration, threaded through `ResolvedIdentity` → middleware → `MeResponse`.
3. **RS256 key rotation with overlap** — `kid`-keyed verification, exactly one active signing pair, one optional verification-only previous key.

### Out of Scope

| Deferred | Why |
|---|---|
| **RESIL-001** — a 401 has no graceful degradation; `sessionExpired` exists in both locales with zero code references (`messages/es.json:21`, `en.json:21`) | Its cost scales with piece 1, but it is an unanswered **product** decision and frontend UX that does not need this lane |
| Google sign-in button branding | Cosmetic, no lane requirement |
| BFF-with-cookies persistent session | Architectural change to the session model, not a debt this cycle creates |
| Narrowing the default role to areas/sensitivity | Requires the model that does not exist yet — this proposal only guarantees the grants are identifiable |

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `identity-provisioning`: a verified subject with no `users` row is **provisioned** instead of rejected; `display_name` becomes part of the resolved identity and of `GET /me`.
- `backend-session-tokens`: issued tokens carry a `kid`; verification resolves the key by `kid` from a trusted set; boot-time key validation changes shape (see Risks).
- `secrets-config`: `kid` / `kid_previous` are non-sensitive and belong in the ConfigMap, not the ExternalSecret — this touches `configmaps-config-no-sensible` (`secrets-config/spec.md:67`), which currently has no case for a *public* key living beside a private one.

## Approach

Provision **inline inside `PostgresIdentityAdapter.resolve()`** (exploration's Approach 1). `resolve()` has exactly one call site (`auth.py:125`), reached *after* `hd` is verified, and `claims.raw` already carries `hd` and Google's `name` claim — so no new DB read is needed to learn the org, and `display_name` (a `NOT NULL` column, `20260603_0001:75`) can use the real profile name instead of the email local part.

The alternative — a second port method called from `auth.py` — was rejected: it risks a second, divergent implementation of effective-permission computation, which is precisely what extracting `_effective_permissions` (`identity_adapter.py:246-255`) exists to prevent.

`org_id` comes from a new `Settings` field validated alongside `google_workspace_hd` at boot (same fail-closed pattern as `_require_google_workspace_hd_when_google_is_the_issuer`). **Not a table**: a `domain_org_map` would ship with one row and zero querying code — the inert-structure anti-pattern this repo already rejected once (`20260824_0003:22-31`).

## Resolved Decisions

### Decision A — provenance: **add `granted_via`, do not rely on the NULL coincidence**

`role='viewer' AND scope_type='org' AND granted_by IS NULL` does identify self-service grants today, with no migration. But it is a **coincidence of two NULLs meaning two different things** — the bootstrap CLI also writes `granted_by = NULL` (`scripts/bootstrap_admin.py:109-118`), distinguished only by `role='org_admin'`. The column is nullable by design for the bootstrap case, and the migration says so (`20260824_0002:53-59`).

Add `role_grants.granted_via text NOT NULL DEFAULT 'admin' CHECK (granted_via IN ('admin','bootstrap','self_service'))`.

Justification:
- This cycle **already carries a migration** for piece 2, so the marginal cost is one additive `ALTER TABLE`.
- The day scope is narrowed, someone must find *exactly these grants* and no others. An implicit invariant is the wrong thing to bet a permission migration on.
- `DEFAULT 'admin'` means existing rows need no data write (Postgres fast default).

### Decision B — insert directly as `status='active'`

`users_active_requires_idp_subject` (`CHECK (status <> 'active' OR idp_subject IS NOT NULL)`, `20260824_0002:210-211`) is satisfied either way, so the constraint does not decide it.

Insert `active` directly. Justification:
- `pending` encodes **"invited, not yet proven"**. A self-service row is proven *before it exists* — the subject was verified upstream at `auth.py:96-129`.
- The "one activation implementation" saving is **illusory**. `_activate_pending` (`identity_adapter.py:308-351`) is a guarded `UPDATE ... WHERE status='pending'` whose entire recovery branch handles *someone else claimed this row with a different subject*. On a row we just created with our own subject that branch is unreachable. The two paths have different preconditions.
- Inserting `pending` and immediately updating to `active` in the same transaction is two writes producing a state **no reader can ever observe**.

## Affected Areas

| Area | Impact | Description |
|---|---|---|
| `postgres/versions/` (new migration) | New | `GRANT SELECT (display_name)` to `mobeats_identity`; `ALTER TABLE role_grants ADD granted_via` |
| `postgres/identity_adapter.py` | Modified | Provisioning branch in `resolve()`; `display_name` in both lookup SQLs |
| `ports/identity_port.py` | Modified | `display_name: str` required (no default — same no-silent-drop rule as `email`, `:40-53`) |
| `api/middleware/auth.py`, `api/routers/identity.py` | Modified | `identity_display_name` state + accessor; `MeResponse.display_name` |
| `adapters/auth/session_token_adapter.py` | Modified | `kid` header on `issue()`; `{kid: pem}` lookup on `verify_token()`; 401 on unknown `kid` |
| `api/settings.py` | Modified | New self-service org field; `kid`/previous-key fields; **boot validator rewritten** |
| `api/dependencies/__init__.py` | Modified | Build and pass the multi-key structures |
| `infra/secrets/40-external-secret-app.yaml`, `charts/.../configmaps.yaml` | Modified | Previous public key property; `kid` values in the ConfigMap |
| `tests/conftest.py` + 4 unit test files | Modified | Every `ResolvedIdentity(...)` construction site gains `display_name` |

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| **Boot validator becomes actively wrong.** `_require_the_key_pair_to_correspond` (`settings.py:948-1010`) derives the public key from the private one and byte-compares. Under overlap a legitimate previous public key *by design* never matches — the process would **refuse to boot** the moment a second key is configured. | High — certain if unaddressed | **Rewrite, do not extend.** Validate correspondence only for the *current signing pair*; check any verification-only key for PEM shape alone. The measured failure this guard was built for (`settings.py:952-957`: boots fine, every login succeeds, every request 401s) must stay caught for the active pair. |
| **Concurrent first logins race.** `users.email` is globally UNIQUE (`20260603_0001:74`) **and** `users.idp_subject` is globally UNIQUE (`20260824_0002:194`) — two concurrent first logins collide on whichever index is checked first. | Medium | Catch `IntegrityError` (23505) and re-read, following `_activate_pending`'s rule that **a unique violation on this path is a rejection, not a 500** (`:316-331` — a 500 escapes above the CORS middleware and the browser shows an opaque "CORS error" on an auth path). **Precision:** the re-read key differs — `_activate_pending` re-reads by `user_id` it already holds; here there is no `user_id`, so recovery must re-run `_lookup(email)` and **fall through to the normal existing-user branch**, which may itself need to activate a `pending` row (the admin-created-concurrently case). This is a new shape, not a reuse. |
| **Deprovisioning moves to Google Workspace.** Today an admin gates entry. After this, anyone in the Workspace enters, and removal means disabling the Google account or setting `status='inactive'`. | Certain — this is the change | Name it as an **ownership transfer of the access lifecycle**, not a side effect. The runbook must state where offboarding now happens; `status='inactive'` remains the in-app kill switch. |
| **"One Workspace domain, one org" becomes load-bearing in two independent places** — the crypto-layer `hd` check and the new self-service org resolution. | Low now, certain eventually | Declared, foreseeable debt. **Trigger:** the first second domain or second org. At that point a single Settings string cannot express a mapping and it becomes a real table + a SELECT before the provisioning INSERT. Both places must be revisited together. |
| **`granted_via` backfill has no precedent.** `role_grants` is `FORCE ROW LEVEL SECURITY` (`20260824_0002:251`) and **no existing migration performs a data `UPDATE`** on these tables. | Medium | `DEFAULT 'admin'` avoids a backfill for the general case. Whether the single bootstrap row is corrected — and by which role, with which GUC — is a **design-phase question**, not an assumption. |
| **`role_grants_org_uq`** (UNIQUE on `(user_id) WHERE scope_type='org'`, `:243`) means a user has at most one org grant. If an admin later upgrades a self-service user's org role via UPDATE, `granted_via` goes stale unless it is re-set. | Low | Spec must state that any write to that row sets `granted_via`. |

## Rollback Plan

| Piece | Rollback |
|---|---|
| 1 — provisioning | Revert the adapter branch. Rows already created stay valid (they are ordinary `active` users with an ordinary `viewer` grant); `granted_via='self_service'` makes them findable for bulk `status='inactive'` if entry must be re-gated. |
| 2 — `display_name` | Revert the API/adapter change. The GRANT is additive and harmless if left; the `alembic` downgrade revokes it. |
| 3 — rotation | Unset the previous-key settings and revert `issue()`/`verify_token()`. Tokens carrying a `kid` still verify against a single-key adapter only if the adapter ignores unknown headers — **the revert must be tested, not assumed.** |

Order matters: piece 3's settings changes gate boot. Revert settings and adapter together or the process will not start.

## Dependencies

- A second `session-token` property in AWS Secrets Manager (`mobeats-kb/dev/session-token`) before the overlap path can be exercised in dev.
- Google's `name` claim is present because the frontend requests `scope: "openid profile email"` (`lib/auth/oidc.ts:140,315`). If that scope ever narrows, `display_name` must fall back to the email local part — the convention `POST /users` already uses (`api/routers/users.py:198`).

## Success Criteria

- [ ] A Tekiio Workspace account with no `users` row signs in successfully and receives a session token, with no admin action.
- [ ] That account's grant is identifiable by `granted_via='self_service'` alone, without inferring from NULLs.
- [ ] `GET /me` returns the person's real `display_name`, not an email local part.
- [ ] A token signed with the current key and a token signed with the previous key both verify during overlap; an unknown `kid` returns 401.
- [ ] The process boots with two configured public keys and refuses to boot when the *current* pair does not correspond.
- [ ] Concurrent first logins for the same brand-new email produce exactly one `users` row and one `role_grants` row, and neither request receives a 500.
- [ ] A non-Workspace or `email_verified=false` account is still rejected before any row is created.
