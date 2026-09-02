# Exploration: multi-domain-workspace-access

Mirror of Engram topic `sdd/multi-domain-workspace-access/explore` (hybrid store; this
filesystem copy is authoritative). Lane declared by the orchestrator; see "Lane" below.

## Why this change exists — measured, not assumed

A real Tekiio Workspace account `prueba.mobeats@tekiio.com` was rejected at login in dev.
The api log gives the reason verbatim:

```
WARNING mobeats_kb.auth auth failure on /auth/session:
account is not part of the 'tekiio.com.ar' Workspace domain (token hd='tekiio.com')
```

The token DOES carry an `hd` claim, valued `tekiio.com`. `OIDCAuthAdapter._require_workspace_domain`
(`infrastructure/adapters/auth/oidc_adapter.py:413-461`) compares by exact equality at `:457`
against the single configured domain. **The rejection is correct behaviour; the configuration
is what is too narrow.**

This matters for the design: had `hd` been *absent* instead, the account would be a personal
(non-Workspace) Google account and a set of allowed domains would not have helped at all.
That branch is ruled out by direct evidence rather than by elimination.

**User-confirmed:** `tekiio.com` and `tekiio.com.ar` are ONE organization. So this is a
set-of-domains problem, not a domain-to-org mapping problem — no new schema, no migration.

## Current state

`Settings.google_workspace_hd` (`api/settings.py:100`) is a single `str`, deployed as
`googleWorkspaceHd: "tekiio.com.ar"` (`charts/mobeats-kb/values-dev.yaml:95`), rendered to the
`GOOGLE_WORKSPACE_HD` ConfigMap key by `charts/mobeats-kb/templates/configmaps.yaml:198`.

## Q1 — the nine references in settings.py

Only **three of the nine are executable code**. The other six are comments and docstrings.

| Line | What it is |
|---|---|
| 94 | comment naming the validator |
| 100 | **CODE** — field declaration: `google_workspace_hd: str = ""` |
| 863 | validator name `_require_google_workspace_hd_when_google_is_the_issuer` |
| 874 | docstring |
| 893 | **CODE** — boot guard, calls `.strip()` on the field |
| 915 | docstring cross-referencing the validator |
| 920 | docstring inside `_require_coherent_self_service_provisioning` |
| 949 | **CODE** — self-service precondition #2, calls `.strip()` on the field |
| 1034 | docstring cross-referencing the validator |

A fourth production reader lives outside this file: `api/dependencies/__init__.py:193` — a
straight pass-through of `settings.google_workspace_hd` into `OIDCAuthAdapter.__init__`.

## Q2 — the guard that MUST NOT relax (highest-consequence finding)

Both `settings.py:893` and `:949` call `.strip()` on the field.

**The safe case — a bare type change.** If the field simply became `list[str]` or
`frozenset[str]`, both call sites raise `AttributeError`. Pydantic converts only `ValueError`,
`TypeError` and `AssertionError` into `ValidationError`, so `AttributeError` propagates raw and
breaks `test_google_issuer_with_empty_workspace_hd_is_rejected`
(`tests/unit/test_settings_google_workspace_hd.py:36-50`), which asserts a `ValidationError`
matching `GOOGLE_WORKSPACE_HD`. That is a *visible forcing function*, not a hazard.

**The dangerous case is a parsing bug.** Verified by execution, not inferred:

```
"".split(",")                                    -> ['']   truthy? True
[d.strip() for d in "".split(",") if d.strip()]  -> []     truthy? False
```

An empty env var comma-splits to a **non-empty list holding one blank string**. Therefore:

- `GOOGLE_WORKSPACE_HD` empty — today's legal state for Keycloak/Cognito — parses to a
  one-element list containing a blank string.
- A boot validator written as "if the Google issuer is configured and the collection is falsy"
  would **NOT fire**, because that list is truthy. This recreates precisely the fail-open state
  the validator at `:863-902` exists to prevent — accepting ANY Google account, personal ones
  included — only relocated from "list is empty" to "list holds only blanks".
- Downstream, an early-return guard of the same shape in the adapter would likewise not fire, so
  the membership test runs against a set holding one blank and rejects every real `hd`. That
  sub-case fails closed, but it converts a boot-time configuration error into an
  indistinguishable runtime 401 — exactly what the boot validator exists to surface earlier.

**MUST for the design:** parsing MUST strip and then filter blank entries, and both validators
MUST test that the *filtered* collection is non-empty, never that the raw list object is truthy.
This is mandatory mutation-coverage territory at apply time.

## Q3 — how the collection reaches the process

No pydantic field in this repo parses a comma-separated string via a `mode="before"` validator.
The only comma-separated-env-var precedent is `infrastructure/workers/backfill_search_index.py:60-66`
(`BACKFILL_ORG_IDS`) — a raw `os.environ.get(...)` split in a standalone script, which does
correctly filter blanks, but is not a `pydantic_settings.BaseSettings` field.

**Verified externally:** a `list[str]`-typed `BaseSettings` field parses its env var as **JSON**
by default. A plain comma string needs a custom `mode="before"` validator or a JSON-array-shaped
ConfigMap value.

**Renaming the env var is unnecessary.** `GOOGLE_WORKSPACE_HD` is deployed. Keeping the name means
today's single-domain value is a valid one-element instance of the new comma-separated shape —
there is nothing to transition.

**Rollout ordering constraint:** the parsing code and any comma-joined ConfigMap value MUST land in
the SAME deploy. `deploy:dev` is one atomic `helm upgrade` moving image and values together, so
this is satisfied when the code and the `values-dev.yaml` edit share a commit.

### Orchestrator addition — the precedent transfers in SHAPE, not in SEMANTICS

The exploration recommends mirroring `oidc_issuer` to `oidc_issuers` (`settings.py:190-217`).
That property exists as described and was read directly. **But its own docstring says:**

> DELIBERATELY NOT A GENERAL RULE. This expands EXACTLY the two known Google spellings and
> nothing else. There is no "strip the scheme" or "also accept http://" generalisation: for
> Keycloak or Cognito the configured value is returned alone, because for those issuers a
> second accepted `iss` would be a widened trust boundary bought for nothing.

So `oidc_issuers` is a **closed, hardcoded expansion** of two equivalent spellings — it parses
NO operator input, and consequently has nothing to blank-filter. Multi-domain needs the opposite:
**open, operator-supplied input**. Copying the shape (a `str` field plus a derived tuple property)
while silently changing the semantics from closed to open is the trap here, and the blank-filter
bug of Q2 is exactly where it lands.

The recommendation still holds — on its other three merits (no env-var rename, avoids pydantic's
JSON-versus-CSV pitfall, current values remain valid single-element inputs) — but NOT on the
strength of the precedent. Do not let an implementer read "same as `oidc_issuers`" and inherit a
closed expansion with no parsing and no filtering.

### Orchestrator addition — exact membership only

The same docstring states the repo's own principle for this area: a widened trust boundary must be
bought for something. Therefore the membership check MUST be **exact equality against an explicit
enumerated set** — never a suffix match, never a wildcard, never a subdomain rule. Suffix matching
on domains is a classic authentication bypass, and nothing in this change's motivation requires it.

## Q4 — the rejection message

Today the message interpolates the single configured domain and the token's `hd`
(`oidc_adapter.py:457-461`).

**No test pins the exact wording.** `test_google_hosted_domain_mismatch_rejected`
(`test_oidc_adapter.py:793-809`) asserts only that `AuthenticationError` is raised.
`test_google_personal_account_with_no_hd_claim_rejected_with_workspace_message` (`:812-843`)
asserts only that the message lacks "missing required claim" and contains "workspace".

The message can therefore be widened freely provided it keeps "workspace" and avoids "missing
required claim". It MUST enumerate the allowed set: with a set configured, an operator reading
"is not part of 'tekiio.com.ar'" cannot tell whether `tekiio.com` was allowed. That exact-value
message is what closed this investigation in two minutes, and it is the only place the `hd` value
is recorded at all (`api/error_handlers.py:146`).

## Q5 — what else assumes ONE domain

- **Frontend** — no domain or `hd` assumption. `tekiio.com` occurrences are placeholder text
  (`NewUserModal.tsx:130`) and test-fixture emails.
- **`.gitlab/ci/build.yml`** — no domain reference; only IdP endpoint values.
- **`self_service_org_id`** — **verified unaffected by tracing its two call sites**
  (`identity_adapter.py:216,324`: read directly, no domain branching anywhere), not merely
  assumed. The previous cycle's debt note
  (`self-service-tekiio-provisioning/design.md:392`, `explore.md:80`, `proposal.md:104`) reads:
  *"TRIGGER: the first second domain or org — the crypto-layer `hd` check and
  `self_service_org_id` must then be revisited together."* Read literally, that trigger has
  fired. Tracing the mechanism shows the note's real justification was a second **org**, not a
  second **domain**: a scalar org id fails only if different domains resolve to different orgs.
  Both domains resolve to the SAME confirmed org, so `self_service_org_id` needs zero changes.
  **Flagged:** the debt marker's wording is broader than its justification — a reader trusting it
  literally would wrongly conclude a migration is now required. It is not, conditional on the
  one-org fact holding. If a second org ever appears, the original note is correct.
- **Spec wording** — `identity-authz-and-areas/specs/oidc-jwks-validation/spec.md:21-31,63-78,105-130`
  normatively describes a singular domain, with Gherkin scenarios keyed to it. Needs a spec delta.

## Affected areas

- `apps/backend/src/mobeats_kb/api/settings.py` — field (`:100`), boot validator (`:863-902`),
  self-service precondition (`:949-956`)
- `apps/backend/src/mobeats_kb/infrastructure/adapters/auth/oidc_adapter.py` — `__init__` param
  (`:143,150`), `_require_workspace_domain` (`:413-461`, equality at `:457`)
- `apps/backend/src/mobeats_kb/api/dependencies/__init__.py:193` — pass-through
- `charts/mobeats-kb/templates/configmaps.yaml:191-198`, `charts/mobeats-kb/values-dev.yaml:91-95`
  (deployed value becomes both domains comma-joined, in the same deploy as the code)
- `apps/backend/tests/unit/test_settings_google_workspace_hd.py`, `test_oidc_adapter.py:793-859`,
  `test_settings_self_service.py`, `test_settings_oidc_issuers.py`, `test_settings_session_token.py`
- `openspec/changes/identity-authz-and-areas/specs/oidc-jwks-validation/spec.md`

## Approaches

1. **A `str` field plus a derived tuple property** (RECOMMENDED) — no pydantic JSON-parsing
   pitfall, no env-var or ConfigMap rename, today's single-domain value is a valid one-element
   input. Cost: the raw field and the derived property are two names for one knob unless naming
   discipline holds; all four readers must migrate to the property. Effort: low.
2. **A `list[str]` or `frozenset[str]` field with a `mode="before"` validator** — one canonical
   field name, but needs the same before-validator anyway; omitting it (an easy oversight)
   silently expects JSON-array ConfigMap values instead of a plain comma string. Effort:
   low-medium.
3. **Rename the env var with a transitional dual-read** — unnecessary: there is nothing to
   transition from, and it adds a second name to keep in sync for no behavioural gain.
   Effort: medium.

**Recommendation: approach 1**, for the three merits listed — explicitly NOT for precedent
(see the orchestrator addition under Q3).

## Lane — orchestrator decision

**Grande on review depth, compressed on planning.** The two dimensions are decided separately
because the repo's own criteria measure different things.

**4R is warranted** on two independent counts from `CLAUDE.md`'s full-4R risk categories, and one
of them was *discovered* by this exploration rather than assumed:

- *"anything that can lose or expose data"* — a wrong entry in the domain set grants org-scoped
  `viewer` read access to everything currently loaded in the RAG.
- *"a new failure mode that is invisible when it fires"* — the blank-filter bug of Q2 makes the
  boot guard silently not fire. That is the textbook instance.

**`propose` and `design` are skipped.** The design is already resolved here: approach 1, with the
blank-filter MUST, the exact-membership constraint, the same-deploy ordering, the message widening,
and the spec delta. Re-deriving it in a design phase is the waste `CLAUDE.md` measured when
planning fell from 26.1% to 6.5% of cycle wall clock. Spec and tasks carry the resolved design.

This overrides the exploration's own "Medio" recommendation on the review dimension. Stated so it
can be vetoed rather than applied silently.

## Risks

- **Blank-filter parsing bug (Q2)** — untested blank-filtering recreates the fail-open state the
  boot validator exists to prevent. Mandatory mutation coverage.
- **Precedent mis-transfer (Q3 addition)** — copying `oidc_issuers`' closed expansion inherits no
  parsing and no filtering.
- **Wildcard or suffix matching** — must be exact membership; suffix matching on domains is an
  authentication bypass.
- **Rollout ordering** — the code and the comma-joined config value must land in the same deploy.
- **Spec drift** — `oidc-jwks-validation` is still normatively singular.
- **Debt-marker nuance (Q5)** — the previous cycle's "second domain or org" trigger reads broader
  than its justification; the no-migration conclusion depends on the one-org fact holding.

## Ready for spec

Yes. Skip `propose` and `design`; go to `sdd-spec` carrying the blank-filter MUST, the
exact-membership constraint, the same-deploy ordering note, the message-must-enumerate-the-set
requirement, the `oidc-jwks-validation` spec delta, and mandatory mutation coverage on both the
boot validator and the adapter membership check.
