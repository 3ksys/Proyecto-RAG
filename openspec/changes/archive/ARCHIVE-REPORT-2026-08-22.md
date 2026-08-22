# Archive Report — conversation-hard-delete — 2026-08-22

**Status**: ARCHIVED
**Verdict**: PASS WITH WARNINGS, 0 CRITICAL

---

## Change Artifacts (Engram Observation IDs)

All SDD phase artifacts have been persisted to Engram with the following observation IDs:

| Artifact | Observation ID | Type |
|----------|---|---|
| Proposal | #2160 | architecture |
| Spec Deltas | #2165 | architecture |
| Design | #2163 | architecture |
| Tasks | #2167 | architecture |
| Verify Report | #2170 | architecture |

---

## Specs Merged

### conversation-endpoints/spec.md

**Action**: Updated (MODIFIED requirements), Extended (ADDED requirements)

| Operation | Count |
|---|---|
| MODIFIED requirements | 4 |
| ADDED requirements | 6 |
| **Total** | **10** |

**MODIFIED blocks (stale-count fixes)**:
1. `rutas-de-conversacion-anidadas-bajo-projects` — "three routes" → "four routes" (added DELETE row to table, renamed scenario, added table guard scenario)
2. `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion` — "four handlers … three routes" → "five handlers… four routes" (added DELETE destruction-prevention clause to scenario)
3. `conversacion-invisible-por-rls-responde-404-no-403` — "three routes" → "four routes", added DELETE non-destruction scenario, added third indistinguishable case (already-deleted)
4. `handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio` — updated scenario counts from three to four routes; updated OpenAPI response documentation

**ADDED requirements**:
5. `borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos` — hard delete endpoint, 204/404, cascade with NO `ON DELETE CASCADE`
6. `compuerta-de-tres-ejes-con-for-update-antes-de-cualquier-statement-destructivo` — three-axis gate with `FOR UPDATE`, project_id closure reason, atomicity guarantee
7. `autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones` — single rule, four handlers, one remark about `Action.READ` universality
8. `unica-ruta-destructiva-autorizada-con-action-read` — guard faillure message enumerates offending routes
9. `conversacion-borrada-durante-la-generacion-de-query-responde-410-gone-terminal` — 410 vs 409 discrimination, `ConversationVanishedError` docstring reconciliation, terminal vs retryable
10. `rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log` — one INFO line, STATED ASSUMPTION, cannot name actor, retention obligation not satisfied

### conversation-persistence/spec.md

**Action**: Updated (MODIFIED requirement), Extended (ADDED requirements)

| Operation | Count |
|---|---|
| MODIFIED requirements | 1 |
| ADDED requirements | 3 |
| **Total** | **4** |

**MODIFIED block (stale-count fix)**:
1. `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` — "sin DELETE" leaf clause moved to historical note; grant now includes DELETE; scenario assertion for DELETE flipped False → True

**ADDED requirements**:
2. `migracion-a8b9c0d1e2f3-amplia-el-grant-en-un-privilegio-sin-politica-nueva` — migration a8b9c0d1e2f3 grants only, no policy, no FK change; downgrade order; data loss declared; privilege-as-flag
3. `borrado-acotado-por-rls-en-los-dos-ejes-verificado-por-comportamiento` — guard inverted privilege → policy; two negatives per axis plus positive control; explicit ROLLBACK; test renamed to reflect new semantics
4. `el-eje-de-proyecto-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene` — no project_id column in child; data-loss characterization scenario; UUID v4 uniqueness assumption stated

---

## Stale-Count Reconciliation

**Five MODIFIED blocks claimed five stale sites in openspec/specs/; all verified genuine:**

| Site | File | MODIFIED Block | Status |
|---|---|---|---|
| `:32,50,54` "las tres rutas" (MUST, scenario title, scenario THEN) | conversation-endpoints/spec.md | `rutas-de-conversacion-anidadas-bajo-projects` | ✓ MERGED |
| `:73,81` "cuatro handlers … las tres rutas" | conversation-endpoints/spec.md | `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion` | ✓ MERGED |
| `:296` "las tres rutas de conversación" | conversation-endpoints/spec.md | `conversacion-invisible-por-rls-responde-404-no-403` | ✓ MERGED |
| `:374,375,382,388` (scenario counts: "three") | conversation-endpoints/spec.md | `handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio` | ✓ MERGED |
| `:232` "sin DELETE" in grant | conversation-persistence/spec.md | `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` | ✓ MERGED |

**Beyond specs — seven additional stale counts fixed in code/tests (not by delta):**
- `api/dependencies/rbac.py` docstring "three" → "four"
- `test_require_dependency.py` docstring "three" → "four"
- `test_conversations_endpoint.py` module docstring, template comments, test docstring, test loop extension
- `test_conversation_endpoints.py` module docstring

All 12 stale-count sites accounted for. No unclaimed site in openspec/specs/. No dangling MUST.

---

## Verification Outcome

**Verdict**: PASS WITH WARNINGS, 0 CRITICAL

- **0 CRITICAL issues** block archive
- **4 WARNING items** (3 from ledger + 1 stale count) carried forward to Known Issues; none affect data-loss invariant
  - Three production comment/docstring stale counts (main.py:142, test_conversation_repository_port.py:6,74)
  - DELETE-vs-DELETE concurrent race: no standing test (RELI-002 carried forward)
- **1 SUGGESTION** (ambiguous Decision-9 citation in test_conversation_persistence_rls.py:10)
- **Coverage**: All 14 operations mapped to real implementation + real covering test ✓
- **Data-loss remedy**: Gate verified (SELECT id+project_id FOR UPDATE) + ordered statements (child→parent) + RLS (via policy) + atomicity (404 inside session.begin()) ✓
- **Migration**: DDL symmetric, DATA loss declared ✓
- **Tasks**: All implementation tasks marked complete (6 units, 39 tasks, all [x]) ✓
- **Stale-count inventory**: 5 spec sites + 7 code/test sites = 12 total ✓

---

## Known Issues (from Ledger + Verification)

Carried forward into CHANGELOG [Unreleased] Known Issues section:

- **W2** — NARROWED: no operator purge, no source→turn cascade, admin-unreachable departed-employee conversations
- **READ-002** — `ConversationVanishedError` dual-meaning docstring, third caller could misinterpret
- **RELI-001** — no test for `RuntimeError` safety net (gate matched → statement diverged → rollback)
- **RELI-002** — no DELETE-vs-DELETE concurrent race test
- **RESI-003** — no metric for discarded LLM generations on 410 path

---

## Archive Actions Taken

1. ✓ **Specs merged**: Both delta specs integrated into live specs with all 5 MODIFIED blocks landing correctly
2. ✓ **CHANGELOG extended**: [Unreleased] section extended with hard-delete entry and Known Issues carried forward
3. ✓ **Stale-count reconciliation**: All 12 stale sites accounted for; no dangling MUST
4. ✓ **Task completion verified**: All implementation tasks (U1–U5 + U6 stale reconciliation) marked complete

**Note**: The git folder move (`openspec/changes/conversation-hard-delete/` → `openspec/changes/archive/conversation-hard-delete/`) and any remaining orchestrator-owned gates (full suite run, ci:validate, metrics logging) are delegated to the orchestrator, per skill boundary.

---

## Traceability

All SDD phase decisions, implementations, verifications, and findings are preserved in Engram observations listed above. This archive report ties them together with spec-merge proof of closure.

**Archived**: 2026-08-22
**Archived by**: Archive executor (SDD archive skill v2.0)
**Observation IDs**: #2160, #2165, #2163, #2167, #2170
