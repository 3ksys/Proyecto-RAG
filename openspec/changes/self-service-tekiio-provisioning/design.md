# Design — Self-Service Tekiio Provisioning

Three pieces, one migration lane. Piece 1 provisions a verified Workspace subject inline in
`PostgresIdentityAdapter.resolve()`. Piece 2 threads `users.display_name` into `GET /me`. Piece 3
makes RS256 rotation possible without killing live sessions.

**Size budget deviation, declared.** The `sdd-design` skill caps this artifact at 800 words. This
document is ~2400. Reason: `openspec/config.yaml` `rules.design` requires sequence diagrams, ADR
rationale and an explicit multi-tenancy/RBAC section, and the repo's own precedent
(`google-idp-and-backend-session/design.md`) is longer still. `CLAUDE.md` states the measured rule
that a brief carrying the **resolved** design is the cheapest lever available. Two of the decisions
below are load-bearing bugs that only exist once the design is written out concretely.

---

## Review order

1. **D2** and **D5** first — they are the two findings that were not in the brief and that a green
   test suite would not have produced.
2. **D3** — the backfill decision, with the evidence that inverts the obvious answer.
3. D1, D4, D6, D7 — control flow, boot validator, unknown-kid policy, rotation sequence.
4. D8 (`display_name`), rollback, not-solved.

---

## D1 — Provisioning control flow

`resolve()`'s current body (`identity_adapter.py:109-168`) is extracted verbatim into
`_resolve_existing(email, sub, iat)`. `resolve()` becomes a three-line dispatcher, which is what
makes the race recovery (D2) reuse the existing-user guards instead of reimplementing them.

```
POST /auth/session                 (auth.py:112-129 — the ONLY caller of resolve())
   │ code exchange + verify_token   → hd, email_verified, name, sub, iat all verified
   ▼
resolve(email, sub, iat, raw)
   │
   ├─ _resolve_existing(email, sub, iat) ──── row found ──▶ existing behaviour, unchanged
   │        │                                              (inactive / subject / iat / pending)
   │        └─ raises CODE_UNKNOWN_USER
   ▼
_provision(email, sub, iat, display_name)          role mobeats_app, org GUC = self_service_org_id
   │  INSERT users   (status='active', idp_subject=:sub, tokens_valid_from=to_timestamp(:iat))
   │  INSERT role_grants (scope_type='org', role='viewer', granted_by=NULL,
   │                      granted_via='self_service')
   │  _effective_permissions(...)                  same transaction, sees both INSERTs
   │
   ├─ ok ──────────────────────────▶ ResolvedIdentity
   └─ IntegrityError ─▶ rollback ─▶ _resolve_existing(email, sub, iat)   ← ONE attempt, no loop
```

**Why inline, not a second port method** — a `provision_if_missing` called from `auth.py` would
need its own effective-permission computation, the exact divergence `_effective_permissions` was
extracted to prevent (`identity_adapter.py:246-255`). Rejected.

**`raw` stops being ignored, and that is a normative contradiction to fix.**
`identity_port.py:119-124` says `PostgresIdentityAdapter` **IGNORES** `raw`, and the adapter honours
it with `del raw` (`:108`). Provisioning reads `raw["name"]`. The docstring MUST be amended to:
`raw` is read for DISPLAY data on the provisioning path only, never for authority. Per `CLAUDE.md`
("borrar o reemplazar código exige revisar si algún requirement lo nombra normativamente"), the spec
sentence that mirrors this docstring must move with it.

`display_name` derivation: `str(raw.get("name","")).strip()` if present, else `email.split("@",1)[0]`
— the fallback `POST /users` already uses (`users.py:198`). `users.display_name` is `text NOT NULL`
(`20260603_0001:75`), so a value is mandatory, never `None`.

**Feature gate = `Settings.self_service_org_id`.** Empty means "off" and reproduces today's
`CODE_UNKNOWN_USER` rejection exactly. Non-empty is refused at boot unless **all four** hold:

| Boot precondition when `self_service_org_id` is set | Why |
|---|---|
| parses as a UUID | The FK `users.org_id → orgs(id)` would otherwise fail at the *first login*, not at boot |
| `google_workspace_hd` non-empty | The entire security premise is the `hd` check, which `OIDCAuthAdapter._require_workspace_domain` **skips when this is empty** (`oidc_adapter.py:398-461`). Self-service with the check skipped provisions *any* account. Same shape as `_require_google_workspace_hd_when_google_is_the_issuer` (`settings.py:833-872`) |
| `"accounts.google.com" in oidc_issuer` | Keycloak/Cognito never emit `hd` at all, so self-service can never be safe there. Declared limitation: no self-service in local dev |
| `session_auth_enabled` | **Non-obvious.** In IdP mode the *middleware* calls `resolve()` on every request (`middleware/auth.py:128-134`). Self-service + IdP mode would make provisioning a WRITE on the per-request path — the exact property `identity_port.py:146-149` removed on purpose. This clause is what makes "`resolve()` has one call site" configuration-enforced instead of code-reading-enforced |

---

## D2 — riesgo real de desfasaje de reloj (severidad CORREGIDA por el orquestador)

> **CORRECCIÓN DEL ORQUESTADOR, 2026-09-01.** La versión original de esta sección declaraba un
> CRITICAL determinístico con este mecanismo: `now()` guarda microsegundos, `iat` trunca al segundo,
> así que un token emitido en el mismo segundo que la fila quedaría por debajo del piso.
> **Ese mecanismo está REFUTADO.** La guarda es
> `if iat < int(tokens_valid_from.timestamp())` (`identity_adapter.py:243`): el piso **también** se
> trunca al segundo, así que la comparación es entero contra entero.
>
> Medido, no razonado — probé la aritmética con la copia exacta de la guarda, con la fila creada a
> `.001`, `.5`, `.7` y `.999999` de segundo: **pasa en los cuatro casos**. La fracción es irrelevante.
>
> Lo que SÍ falla es otra cosa, y es real: **desfasaje de reloj entre RDS y el pod.** `now()` viene
> del reloj de Postgres y `iat` del reloj del proceso Python. Con la base adelantada ≥1 s respecto de
> la app, `int(floor)` supera a `iat` y **toda request de esa sesión da 401**. Medido: 0 s pasa, 1 s
> rechaza, 2 s rechaza, 5 s rechaza.
>
> Severidad: de CRITICAL determinístico a **riesgo condicionado** — requiere desfasaje ≥1 s con la
> base adelantada. En AWS los dos relojes van por NTP, así que es improbable pero no imposible, y su
> síntoma sería idéntico al descrito: login exitoso y 401 en todo lo siguiente.
>
> **El fix propuesto NO cambia y sigue siendo el correcto**, ahora por una razón mejor: derivar el
> piso del `iat` del propio token elimina la dependencia de que dos relojes coincidan, en vez de
> corregir un truncamiento que no existe. Medido: con el piso derivado del `iat`, pasa.
>
> Este es el motivo por el que el gatekeeper existe. La etiqueta `deterministic` de un hallazgo es la
> confianza del agente, no una verificación.

`users.tokens_valid_from` es `NOT NULL DEFAULT now()` (`20260824_0002:196`), y `now()` es el
timestamp de **inicio de transacción** tomado del reloj de la base. `issue()` sella
`iat = int(time.time())` (`session_token_adapter.py:85`) desde el reloj del proceso.

La activación por admin no expone esto: `_ACTIVATE_PENDING_SQL` (`:54-58`) no toca
`tokens_valid_from`, así que el piso quedó fijado minutos o días antes del token y cualquier
desfasaje de segundos es irrelevante. **El auto-aprovisionamiento es el primer camino donde la
creación de la fila y la emisión del token son simultáneas**, y por lo tanto el primero donde el
desfasaje entre los dos relojes puede decidir el resultado.

**Fix, elegido por ser una propiedad de DATOS y no de flujo de control** — la preferencia que este
esquema ya declara (`20260824_0002:199-208`, "the layer that does not depend on remembering"):

```sql
INSERT INTO users (id, org_id, email, display_name, status, idp_subject, activated_at, tokens_valid_from)
VALUES (:id, :org, :email, :display_name, 'active', :sub, now(), to_timestamp(:iat))
```

The floor becomes the Google token's own `iat`, so both checks pass by equality and survive any
refactor that re-runs the guard. Rejected alternative: skip the guard on the provisioning branch —
that leaves `resolve_by_user_id` broken, which is where the 401 actually fires.

`iat` is attacker-irrelevant here: it comes from a verified Google ID token, and a lower floor on a
user who did not exist revokes nothing. **`iat is None` is a refusal to provision**, fail-closed and
symmetric with `_require_iat_after_revocation_floor`'s own rule; `oidc_adapter.py` sets
`require_iat: True` so it is unreachable through the production verifier.

---

## D3 — `granted_via`: `DEFAULT 'admin'` only. No backfill. The one bootstrap row stays mislabelled.

The brief asked for an honest weighing. The honest answer is that the backfill **cannot be verified
where it runs**, and would be verified green where it doesn't matter.

`role_grants` is `FORCE ROW LEVEL SECURITY` (`20260824_0002:251`) with
`tenant_isolation_role_grants ... USING (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)`
(`:252-259`). FORCE RLS subjects the table **owner**; only a true superuser bypasses it.

| Where the migration runs | As | RLS at migration time | A bare `UPDATE role_grants ...` |
|---|---|---|---|
| Integration tests | `postgres`, a real superuser (`tests/support/postgres_endpoint.py:131`) | bypassed | affects the row, **reports success** |
| CI service container | `POSTGRES_USER: postgres` (`.gitlab/ci/test.yml:56`) | bypassed | same |
| Local CNPG | `mobeats_kb`, explicitly `ALTER ROLE mobeats_kb SUPERUSER` (`charts/.../postgres-cluster.yaml:83`) | bypassed | same |
| **AWS dev/prod** | RDS master `mobeats_kb`, `rds_superuser` — **not a real superuser** (`infra/secrets/30-migration-job.yaml:7`) | **enforced** | GUC unset → `org_id = NULL` → **0 rows, no error** |

The repo already knows this and wrote it down twice: `infra/secrets/60-bootstrap-admin.yaml:29` — "El
master también está sujeto a FORCE RLS — no es superuser en RDS"; `50-seed-org-project.yaml:7-9` —
same, which is why those Jobs set `app.current_org_id` before their INSERTs.

So a backfill UPDATE is a **silent no-op in the only environment that has the row**, and green
everywhere it is tested. `CLAUDE.md` records this exact defect already found once ("un `INSERT` que
era no-op silencioso"). Writing it "correctly" — `SELECT id FROM orgs` then `set_config` per org
inside the migration — would be the first GUC-aware data migration in the repo, and the first one
whose correctness is untestable by the suite that runs it.

**Precedent correction to the brief:** there IS one data DML on `role_grants` in a migration —
`DELETE FROM role_grants WHERE scope_type = 'area'` (`20260824_0003:160`). It is not a
counter-example, it is the contrast: that DELETE is immediately followed by re-adding a narrowing
CHECK, which **validates against surviving rows and fails loudly** if the DELETE was blocked. A bare
UPDATE has no such self-check. (Which also means that downgrade is itself RDS-suspect — noted as
pre-existing, out of scope.)

**Decision.** Ship `ALTER TABLE role_grants ADD COLUMN granted_via text NOT NULL DEFAULT 'admin'
CHECK (granted_via IN ('admin','bootstrap','self_service'))`. Fast default, no table rewrite, no data
write. The single bootstrap row (`granted_by IS NULL AND role='org_admin'`) is labelled `'admin'` and
that is **wrong but harmless and documented**: the query the next cycle needs is
`granted_via = 'self_service'`, which is exact regardless. The pre-existing
`granted_by IS NULL AND role='org_admin'` predicate remains available for the bootstrap row and is
not made worse by this column.

**Every writer must set the column explicitly** — the default is for *existing* rows, not a licence
for new ones:

| Writer | Value | File |
|---|---|---|
| `POST /users` | `'admin'` | `api/routers/users.py:88-91` |
| bootstrap CLI | `'bootstrap'` | `scripts/bootstrap_admin.py:109-118` (runs in AWS as the tested artifact, `infra/secrets/60-bootstrap-admin.yaml:17-19`) — so the bootstrap row created *after* this migration is labelled correctly; only the one already there is not |
| self-service | `'self_service'` | new SQL in `identity_adapter.py` |

There is no `UPDATE role_grants` anywhere in `apps/` today (verified), so proposal RISK-006 (stale
`granted_via` on an admin upgrade) has no current writer; it is a spec MUST on future writers only.

---

## D4 — The boot validator splits. It does not relax.

`_require_the_key_pair_to_correspond` (`settings.py:948-1010`) derives the public key from the
private one and byte-compares. With overlap, a legitimate previous public key never matches — the
process would refuse to boot the moment a second key is configured.

The rewrite keeps that method's **body verbatim**, renamed
`_require_the_current_pair_to_correspond`, and adds a second, different check for the
verification-only key. Refusals go from 4 to 9:

| # | Condition | Boot | Rationale |
|---|---|---|---|
| 1 | all `SESSION_TOKEN_*` empty | OK | pre-flip / IdP mode (existing) |
| 2 | subset of {private, public, issuer, audience, **kid**} set | REFUSE | existing "all or none", widened to five |
| 3 | private or public not PEM-shaped | REFUSE | existing |
| 4 | CURRENT pair does not correspond | REFUSE | existing, measured (`:952-957`) — **unchanged, and it still fires when a previous key is configured** |
| 5 | `kid_previous` set, `public_previous` empty | REFUSE | operator believes overlap is on; old-key tokens 401 with no config error — the failure class these validators exist for |
| 6 | `public_previous` set, `kid_previous` empty | REFUSE | lookup is by `kid`, so the key can never be selected. Inert configuration that reads as protection — the anti-pattern named at `20260824_0003:22-31`. It also invites a future "try every key" fallback, which is D6's hole |
| 7 | `public_previous` unparseable as a public key | REFUSE | same class as #3/#4 for the current public key |
| 8 | `kid_previous == kid` | REFUSE | the map collapses to one entry and the previous key is silently unreachable — a rotation that appears to overlap and does not |
| 9 | `public_previous` is the SAME key as `public` | REFUSE | a rotation that rotated nothing. Compared as normalized `SubjectPublicKeyInfo` DER (the same `public_bytes` normalization #4 already uses), **not** PEM text, so a re-encoded copy does not slip through |

`kid` is **required** whenever the signer is configured (no code default). The half-finished rotation
is precisely what #4 exists to catch, and an unnamed key makes #8 more likely. The chart supplies the
default so a `helm upgrade` never lands the new image without it — code fails closed, chart always
provides. `SESSION_TOKEN_KID`/`SESSION_TOKEN_KID_PREVIOUS` go in the ConfigMap
(`charts/.../configmaps.yaml`), not the ExternalSecret: they are labels, not secrets.
`SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS` follows the current public key's placement.

Composition-root guard: `RS256SessionTokenAdapter.__init__` raises if `signing_kid not in
verification_keys`. Cheap, and it kills "signs with a key it cannot verify" at construction rather
than at the first request.

**The RED test that matters** is not "overlap boots". It is: *a mismatched CURRENT pair still refuses
to boot **while a valid previous key is configured***. The bug this rewrite can introduce is "skip
correspondence whenever overlap is on", and only that test sees it.

---

## D5 — Not in the brief: the tokens live *right now* carry no `kid` at all

Every session token in flight today was signed by `issue()` without a `headers=` argument
(`session_token_adapter.py:95`). Under kid-keyed verification, `header.get("kid")` is `None` → D6
rejects → **every live session dies at the moment piece 3 deploys**, which is the exact outcome this
piece exists to prevent.

| Option | Cost |
|---|---|
| Reject a missing `kid` (chosen) | one forced re-login for everyone logged in at deploy time |
| Treat a missing `kid` as "the current key" | a permanent fallback on the verification path. It grants nothing an attacker did not already have — such a token still must verify against the current public key — but a "temporary" branch on a verification path is what design D6 exists to forbid, and it is the branch that gets forgotten |

Chosen: reject, and pay the one-time invalidation **now**, because now is its historic minimum — the
user base at this instant is the handful of admin-created rows, and piece 1 has not yet multiplied
it. One Google click each. Must be in the runbook, or it reads as an outage.

---

## D6 — An unknown `kid` is a REJECTION. Never a fallback.

Security boundary, stated explicitly:

- `kid` absent, empty, or **not a `str`** → 401. The type check is not pedantry: `header.get("kid")`
  is attacker-controlled JSON, and a `dict` there makes the mapping lookup raise `TypeError` → 500
  on an auth path, which `identity_adapter.py:316-327` documents as costing the browser an opaque
  "CORS error" because the catch-all runs above the CORS middleware.
- `kid` present but not in the configured map → 401. **No trying the other keys.** A verifier that
  tries every configured key makes `kid` decorative and makes the set of accepted keys a property of
  configuration rather than of the token — the "documented control that does nothing" class this repo
  has shipped once already (`session_token_adapter.py:137-144`).
- Order is unchanged and load-bearing: **algorithm allowlist first**, then the `kid` lookup, then
  `jwt.decode`. Both read the unverified header; neither hands a key to the decoder before the
  allowlist has run.
- The message names the failure for the **log**; the response stays the generic 401 from
  `_auth_error_handler` (design D11 — a caller presenting a token has proven nothing).

---

## D7 — Rotation sequence, and the ordering trap

TTL is 28800 s (`settings.py:132`), leeway 30 s (`:137`).

```
t0  ONE atomic config write, five values together:
       private=NEW  public=NEW  kid=NEW  public_previous=OLD  kid_previous=OLD
    → one helm upgrade (api + ConfigMap + ExternalSecret refresh)
t0+ rollout: new pods sign kid=NEW; OLD pods still sign kid=OLD until they stop
t1  = rollout COMPLETE  (not rollout start — see below)
t1 + 8 h + 30 s  ← earliest safe removal. Operational rule: 9 h.
t2  remove public_previous AND kid_previous together (validator #5/#6 enforces "both or neither")
    → second helm upgrade
```

**The trap the runbook must name:** the current pair must correspond (#4), so the new private key
cannot be written without the new public key in the same write. An operator who updates Secrets
Manager in two steps gets a boot refusal — that is the validator working, not a bug.

**Why the window starts at rollout completion:** during a rolling update, old pods keep signing with
the old key. The last old-key token is minted when the last old pod stops serving, so a window
measured from rollout *start* is short by the drain time.

**Overlap is also the window in which a leaked old key still mints usable sessions.** So overlap is a
convenience, never extended "just in case". If the old private key is compromised, skip t1-t2:
remove the previous key immediately and accept that every session signed with it dies. Removing it
from the map *is* the revocation — there is no other lever for a key-scoped revoke.

---

## D8 — `display_name` into `GET /me`

Mirrors exactly how `email` was added. Nine touch points:

| # | File | Change |
|---|---|---|
| 1 | new migration | `GRANT SELECT (display_name) ON users TO mobeats_identity` — additive; `identity_lookup_users` policy untouched (`20260824_0002:313-316,324-330`) |
| 2 | `identity_adapter.py:32-34` | `_LOOKUP_SQL` + `display_name` |
| 3 | `identity_adapter.py:48-50` | `_LOOKUP_BY_ID_SQL` + `display_name`; delete the ", yet" clause at `:46-47` |
| 4 | `identity_adapter.py:268-306` | both `_lookup*` tuples widen |
| 5 | `ports/identity_port.py:60` | `display_name: str`, required, **before** `org_role` (which has a default) |
| 6 | `identity_adapter.py:158,206` + `tests/conftest.py`, `tests/unit/test_users_router.py`, `test_require_dependency.py`, `test_middleware_session_auth.py`, `test_auth_session_endpoint.py` | 6 construction sites |
| 7 | `api/middleware/auth.py:156` | `request.state.identity_display_name = identity.display_name` |
| 8 | `api/middleware/auth.py:188-211` | `get_current_identity_display_name`, same shape incl. the deliberately-unused `claims: Claims = Depends(get_current_claims)` edge (`:167-175` explains why it is not decorative) |
| 9 | `api/routers/identity.py:40,52,59` | `MeResponse.display_name` + handler |

**For an existing user, `display_name` comes from the ROW, never from the Google `name` claim.** Only
provisioning writes it. Otherwise an admin-set display name would be silently overwritten on every
login by whatever the person has in their Google profile.

`api/routers/users.py` is unaffected — it reads `display_name` under `mobeats_app`, a different role
and a different GRANT (`users.py:73,93`).

---

## Multi-tenancy / RBAC impact

- Provisioning writes under `mobeats_app` with `app.current_org_id` set to `self_service_org_id`, so
  `tenant_isolation_users` / `tenant_isolation_role_grants` `WITH CHECK` are satisfied by
  construction — the same shape `POST /users` uses (`users.py:203`).
- `mobeats_identity` gains exactly one more readable column and **no** verb. It structurally cannot
  provision.
- The new grant is `scope_type='org'`, `role='viewer'` = `{Action.READ}` (`rbac.py:30`), which expands
  dynamically to **every** collection in the org via `_ORG_COLLECTIONS_SQL` (`identity_adapter.py:74`).
  The proposal's declared invariant holds: safe only while no collection holds restricted content.
  `granted_via='self_service'` is what makes those grants findable when the sensitivity model lands.
- `role_grants_org_uq` (`20260824_0002:243`) guarantees at most one org grant per user, so the
  provisioning INSERT cannot create a second one.
- Composite FK `role_grants(user_id, org_id) → users(id, org_id)` (`:230`) is satisfied because both
  INSERTs share the transaction.

---

## Rollback — three pieces, three independent levers

| Piece | Lever | Migration rollback needed? |
|---|---|---|
| 1 — provisioning | **Clear `SELF_SERVICE_ORG_ID` in the ConfigMap.** One value, one helm upgrade, no image change. Behaviour returns to today's `CODE_UNKNOWN_USER` rejection | **No.** Rows already created remain ordinary `active` users with an ordinary `viewer` grant; `granted_via='self_service'` makes them findable for a bulk `status='inactive'` if entry must be re-gated |
| 2 — `display_name` | Revert the API/adapter commit. The GRANT is additive and harmless if left | No. `alembic downgrade` revokes it via `DROP OWNED BY mobeats_identity` (`20260824_0002:353`) — note that sweeps **all** of that role's privileges, so downgrading past this revision is not a surgical revoke |
| 3 — rotation | Unset `kid_previous`/`public_previous`, revert `issue()`/`verify_token()` **together with** the settings, because #2 gates boot | No |

**Ordering rule for piece 1:** revert code *before* the migration, never after. `granted_via` is
`NOT NULL` with no default in the new INSERT's column list, so dropping the column while the
provisioning code is live makes every first login fail. The column is safe to leave forever.

**Piece 3's revert must be tested, not assumed.** A single-key adapter receiving a token that carries
a `kid` header is *expected* to ignore the header and verify normally (python-jose consults `kid`
only for JWK-set keys, not a PEM string) — expected, not verified. A test pins it.

---

## Testing strategy

| Layer | What | Why this one |
|---|---|---|
| Integration (Docker required) | Brand-new email + verified `hd` → exactly one `users` row, one `role_grants` row, `granted_via='self_service'`, and a session token that **works on the next request** | The only test that catches D2. A unit test with a mocked clock will not |
| Integration | Two concurrent first logins, same new email → one row, two 200s or one 200 + one deliberate 401, **never a 500** | D2/race |
| Integration | Admin creates `pending` concurrently → provisioning loses, recovery activates it | the branch the brief called out |
| Integration | `SELF_SERVICE_ORG_ID` empty → unchanged 401 `access_check_failed` | the rollback lever actually rolls back |
| Integration | `GET /me` returns the Google `name` for a provisioned user and the DB value for an admin-created one | D8's "never overwrite" rule |
| Unit (settings) | all 9 rows of D4's table, **especially #4-with-previous-configured** | the rewrite's own failure mode |
| Unit (adapter) | current-kid token verifies; previous-kid token verifies; unknown kid 401; **missing** kid 401; non-string kid 401 not 500 | D5/D6 |
| Unit | `__init__` raises when `signing_kid ∉ verification_keys` | composition-root guard |
| Migration | upgrade → `granted_via='admin'` on every pre-existing row, `NOT NULL`, CHECK rejects a fourth value; downgrade drops the column | no data write to verify, by design (D3) |
| Mutation (mandatory — security boundary) | the `kid` lookup, the four boot preconditions of D1, D4 #4, and `tokens_valid_from=to_timestamp(:iat)` | `CLAUDE.md`: mutation is obligatory where the code is a guard or a security frontier. Run **last**, against shipping code |

Guards to include in every focused set: `token-ledger`, `text-field`, contrast, `no-light-mode`,
`no-viewport-height-in-app-shell-pages`. Full suite once, in the gates phase.

## Threat matrix

**N/A** — no routing, shell command, subprocess, VCS/PR automation, executable-file classification,
or process-integration boundary is introduced. The security boundaries here (token verification,
RLS-gated INSERT, boot validation) are covered by D1's precondition table, D4's refusal table, D6,
and the mutation row above.

---

## Deliberately NOT solved

| Not solved | Why |
|---|---|
| The one bootstrap row labelled `granted_via='admin'` | D3. The backfill cannot be verified where it runs and would report success where it doesn't matter. The query the next cycle needs (`= 'self_service'`) is exact either way |
| Narrowing the default `viewer`/`org` grant | Needs the areas/sensitivity model that does not exist. `granted_via` exists to make it findable, not to fix it |
| A `domain → org` mapping | One Workspace domain, one org. A table would ship with one row and zero querying code (`20260824_0003:22-31`). TRIGGER: the first second domain or org — the crypto-layer `hd` check and `self_service_org_id` must then be revisited together |
| The one-time session invalidation at piece 3's deploy | D5. Paid now, at its historic minimum, rather than carrying a permanent fallback |
| JWKS endpoint / automatic rotation | Two configured keys and a manual 2-step upgrade are enough for one signer and no external verifier |
| Self-service in local dev | D1's boot precondition excludes non-Google issuers, because `hd` is the whole premise |
| RESIL-001 (401 has no graceful degradation) | Unanswered product decision + frontend UX; `sessionExpired` exists in both locales with zero code references. Out of this lane |
| `20260824_0003:160`'s downgrade `DELETE` being RDS-suspect for the same FORCE-RLS reason | Pre-existing, fails loudly rather than silently (the re-added CHECK validates), out of scope. Recorded so it is not rediscovered |

---

## Corrections to the brief

1. **`tokens_valid_from` y el desfasaje de reloj (D2) — hallazgo válido, MECANISMO REFUTADO por el
   orquestador.** El agente lo reportó como CRITICAL determinístico por truncamiento de
   microsegundos. Eso es falso: la guarda es `iat < int(tokens_valid_from.timestamp())`
   (`identity_adapter.py:243`), o sea que el piso **también** se trunca al segundo, y medido con la
   copia exacta de la guarda pasa con la fila creada a `.001`, `.5`, `.7` y `.999999`.
   Lo que queda en pie es un riesgo **condicionado y real**: con el reloj de RDS adelantado ≥1 s
   respecto del pod, `int(floor)` supera al `iat` y toda request de esa sesión da 401 (medido: 0 s
   pasa, 1 s / 2 s / 5 s rechazan). El auto-aprovisionamiento es el primer camino donde la creación de
   la fila y la emisión del token son simultáneas, así que es el primero donde los dos relojes
   deciden el resultado. **El fix propuesto no cambia y ahora tiene una razón mejor**: derivar el piso
   del `iat` del propio token elimina la dependencia de que dos relojes coincidan.
2. **NEW — today's live tokens carry no `kid` (D5).** Piece 3's first deploy invalidates every session
   unless a missing `kid` has a rule. The brief asked about an *unconfigured* kid, not an *absent* one.
3. **The backfill answer inverts once RLS is accounted for (D3).** The brief framed it as
   accept-the-mislabel vs. establish-the-precedent. The real constraint is that the UPDATE runs as
   `rds_superuser` under `FORCE ROW LEVEL SECURITY` with no org GUC → **0 rows, no error**, while every
   test environment runs it as a true superuser and reports success
   (`tests/support/postgres_endpoint.py:131`, `.gitlab/ci/test.yml:56`,
   `charts/.../postgres-cluster.yaml:83` vs. `infra/secrets/30-migration-job.yaml:7`,
   `60-bootstrap-admin.yaml:29`).
4. **Refinement, not a contradiction:** "zero data `UPDATE`s on `users`/`role_grants` in any migration"
   is exact. There IS a data `DELETE` — `20260824_0003:160` — and it is the useful contrast: it is
   followed by a validating CHECK re-add, so it fails loudly where a bare UPDATE would not.
5. **`resolve()`'s recovery needs a self-service boot precondition the brief did not name (D1).**
   `middleware/auth.py:128-134` calls `resolve()` per request in IdP mode, so provisioning must be
   gated on `session_auth_enabled` or it becomes a write on the per-request path.
6. **`raw` is normatively documented as ignored (`identity_port.py:119-124`).** Reading `name` from it
   contradicts a MUST-shaped docstring that a spec sentence mirrors; both move together.
7. **Line cites verified, all correct:** `display_name text NOT NULL` `20260603_0001:75`;
   `idp_subject text NULL UNIQUE` `20260824_0002:194`; `granted_by uuid NULL` `:229`; composite FK
   `:232`; `mobeats_identity` GRANT `:313-316`; `settings.py:948`.
8. **Minor:** `_LOOKUP_SQL` (`identity_adapter.py:32-34`) does **not** select `email` — it is the
   lookup key, and `resolve()` returns `email=email` from its parameter (`:166`). "Both lookup SQLs"
   is right for `display_name`; it is not a symmetric mirror of how `email` was added.
