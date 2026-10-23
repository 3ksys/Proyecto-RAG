# Verify report — `usuarios-invitacion-y-borrado`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 3
suggestions: 1
requirements: 23/23
scenarios: 136/136
test_command: (apps/backend) KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -q -p no:cacheprovider <18 archivos de test del cambio> ; (apps/frontend) npx vitest run --maxWorkers=3 <23 archivos del cambio + guards transversales> ; (apps/backend) KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -q -p no:cacheprovider tests/integration/test_auth_session_revocation.py tests/integration/test_personal_projects_endpoints.py tests/unit/test_identity_adapter_guards.py
test_exit_code: 0
test_output_hash: sha256:5b80a7ebf301020d785a897fae15dd7df8fb32babaa9f1d31b0e946f99835ddc
build_command: uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports && npm run lint && npm run typecheck && npm run typecheck:e2e && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
build_output_hash: sha256:caaf3e3803f28ac2d7415236294161a0dee5ac3663752ab21c4867c3544fc059
```

`test_output_hash` es el digest de las salidas concatenadas de las cuatro corridas de test, en el orden
de la tabla de evidencia (pytest dirigido, vitest dirigido, vitest de guards, pytest de los tres
archivos sin cambios que alojan verificadores citados); incluyen tiempos, así que no es reproducible
byte a byte. `build_output_hash` es el digest de las salidas concatenadas de los nueve gates estáticos,
en el orden de `build_command`.

- Carril: **Grande** (migración de `users`, ruta destructiva nueva, corte de sesiones, permiso IAM).
  Origen: **UAT-54779** parte **U-02b** (envío real de la invitación y reenvío) y **P-11** (borrar y
  desactivar usuarios), agrupados en un mismo ciclo. Rama `feat/usuarios-invitacion-y-borrado`, HEAD
  `4a43db91`, árbol limpio al empezar.
- Modo: **Strict TDD**, store híbrido. Verificación final independiente: no abre review, corrección ni
  mutación.
- Fecha: 2026-10-23. Corridas secuenciales, exit codes reales (salida redirigida a archivo, sin pipes
  sobre el runner). `docker version` 28.1.1 y `KB_REQUIRE_INTEGRATION=1`: un salteo de integración es
  un fallo. Vitest lanzado desde `apps/frontend` con cwd `C:\…` (unidad en mayúscula, confirmado con
  `process.cwd()`) y `--maxWorkers=3`; se cuentan los archivos que reportaron tests.
- Artefactos: `proposal.md`, `design.md` (D1-D11), `explore.md`, `tasks.md`, `apply-progress.md`,
  `reviews/ledger.md`, 6 deltas en `specs/` (`user-invitations` nueva; `api-endpoints`,
  `identity-provisioning`, `conversation-endpoints`, `frontend-app-shell`, `secrets-config`). Engram:
  explore #3308, decisiones de producto #3309, proposal #3310, design #3311, spec #3312, tasks #3313,
  apply-progress #3314.

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 3 WARNING (W1 receipt nativo, W2 coverage por archivo, W3 pasos manuales de la fase 9
abiertos por diseño), 1 SUGGESTION. Ningún test falla, ningún escenario queda sin verificador que
resuelva y pase, ningún MUST colgado.

## Evidencia de ejecución (HEAD `4a43db91`)

| paso | comando | resultado | rc |
|---|---|---|---|
| backend dirigido | pytest sobre los 18 archivos de test agregados o modificados por el cambio (5 de integración: `test_identity_provisioning`, `test_user_invitation_migration`, `test_users_admin_role`, `test_users_invitation`, `test_users_lifecycle`; 13 unit: `test_destructive_route_authorization`, `test_email_domain`, `test_iam_ses_wiring`, `test_invitation_chart_wiring`, `test_invitation_logging_pii`, `test_invitation_mailer_composition`, `test_invitation_message`, `test_invitation_throttle`, `test_rfc7807_handlers`, `test_s3_adapter`, `test_ses_invitation_mailer`, `test_settings_invitation_email`, `test_users_router`) | **324 passed**, 0 skipped, 0 failed (111,6 s) | 0 |
| backend, verificadores en archivos sin cambios | `test_auth_session_revocation.py`, `test_personal_projects_endpoints.py`, `test_identity_adapter_guards.py` (alojan 4 verificadores citados por los deltas MODIFIED) | **30 passed**, 0 skipped | 0 |
| frontend dirigido | vitest sobre los 23 archivos de test agregados o modificados + `token-ledger`, `no-viewport-height-in-app-shell-pages` | **25/25 archivos reportaron**, **314 passed** | 0 |
| guards transversales | vitest `components/text-field`, `no-light-mode-tokens`, `token-contrast` (`native-control-themed-background` corrió arriba, es archivo del cambio) | **3/3 archivos**, **35 passed** | 0 |
| ruff | `uv run ruff check .` | All checks passed! | 0 |
| formato | `uv run ruff format --check .` | 544 files already formatted | 0 |
| tipos backend | `uv run mypy src` | no issues found in 241 source files | 0 |
| capas | `uv run lint-imports` | Contracts: 3 kept, 0 broken | 0 |
| lint | `npm run lint` | No ESLint warnings or errors | 0 |
| tipos | `npm run typecheck` | sin errores | 0 |
| tipos e2e | `npm run typecheck:e2e` | sin errores | 0 |
| citas | `python scripts/check-spec-citations.py` (raíz) | índice 3228 pytest / 2774 vitest-playwright; **2169 tipadas, 27 no resueltas**, ninguna nueva | 0 |
| CI | `task ci:validate` | yml OK; metrics health OK (ninguna fila desde la fecha de corte incumple); citas 2169/27 OK | 0 |

Nota sobre el primer intento del dirigido de frontend: dos rutas de guards pasadas a vitest no existían
(`tests/unit/text-field.test.ts`, `tests/unit/no-light-mode.test.ts`); vitest las filtra como patrón sin
error y reportó 25 de 27 argumentos. Se detectó por el **conteo de archivos**, no por el exit code, y se
corrieron los nombres reales (`components/text-field.test.tsx`, `no-light-mode-tokens.test.ts`) más
`token-contrast.test.ts` en la fila de guards.

**Suites completas: citadas, no re-corridas.**

- Backend: corrió una vez en los gates (6.2, sobre `a78c49cc`): **3867 passed + 1 skipped = 3868 =
  colectados**, 260 archivos, todos los chunks rc 0. El skip es la exención declarada en
  `.gitlab/ci/test.yml` (`test_e2e_auto_instrumentation.py:495`).
- Frontend: re-corrió en la corrección post-4R (sobre `0ae9665d`): **213/213 archivos, 2330 passed, 2
  skipped** (los `it.skip` preexistentes de `ChatPanel.test.tsx`).
- Después de eso solo se agregaron tests: `git diff --stat e59c54ee HEAD -- apps infra` = **2 archivos**
  (`tests/unit/test_invitation_logging_pii.py` +69/-9, `tests/unit/components/EditUserModal.test.tsx`
  +45), los dos dentro del dirigido de arriba.

## Spec compliance (6 deltas, 23 requirements, 136 escenarios)

**Escenarios agregados por este verify (2).** La mutación final (7.4) mató tres sobrevivientes con dos
tests nuevos que ningún escenario nombraba. Para que los specs nombren a sus verificadores, se agregaron
dos escenarios a los deltas, antes del archivado:

| delta | requirement | escenario nuevo | verificador |
|---|---|---|---|
| `user-invitations` | `los-registros-de-invitacion-nunca-contienen-emails` | un fallo que no se pudo registrar tampoco filtra el email | `test_unrecorded_invitation_failure_logs_never_contain_the_email` (`test_invitation_logging_pii.py:284`) |
| `frontend-app-shell` | `el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado` | una asignación de acceso tardía no toca el modal reabierto | `test_edit_user_modal_late_subject_assignment_after_close_does_not_touch_the_reopened_modal` (`EditUserModal.test.tsx:942`) |

Con eso el total pasa de 134 a **136** escenarios.

**Citas.** 162 nombres `test_*` únicos en los 6 deltas; **159 resuelven** contra `apps/backend/tests`
(`def test_`) y `apps/frontend/tests` (cualquier literal `test_…` en `it`, `it.each`, `test`,
`test.each`), con un índice construido sin truncar. Los **3 que no resuelven no son verificadores**:
son el nombre VIEJO de un test renombrado o reapuntado, citado en la misma línea que el nombre nuevo, y
los tres ya están así en los specs principales:

- `test_get_users_management_viewer_returns_403` → renombrado a `test_get_users_management_without_permission_returns_403`
- `test_get_users_management_admin_returns_role_and_status` → reapuntado a `test_get_users_management_returns_subject_and_status`
- `test_conversation_delete_is_the_only_destructive_route_without_a_capability` → reapuntado a `test_every_destructive_route_declares_its_containment`

**Cada escenario tiene al menos un verificador que resuelve** (0 escenarios sin cita). Los 159
verificadores viven en 31 archivos de test, y **los 31 corrieron en esta verificación con rc 0**: 27 en
los dirigidos y los 3 archivos sin cambios de la segunda fila (cruce archivo por archivo, 0 faltantes).

| capability | operación | requirement | escenarios | resultado |
|---|---|---|---|---|
| `api-endpoints` | ADDED | `los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado` | 2 | COMPLIANT |
| | ADDED | `delete-users-elimina-solo-un-usuario-pending` | 6 | COMPLIANT |
| | ADDED | `put-users-deactivation-desactiva-y-reactiva` | 10 | COMPLIANT |
| | ADDED | `post-users-invitation-reenvia-la-invitacion-de-un-pending` | 2 | COMPLIANT |
| | ADDED | `las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids` | 2 | COMPLIANT |
| | MODIFIED | `get-users-gestion-de-org-admin` | 4 | COMPLIANT |
| | MODIFIED | `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` | 20 | COMPLIANT |
| `conversation-endpoints` | MODIFIED | `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` | 14 | COMPLIANT |
| `frontend-app-shell` | ADDED | `el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado` | 15 (+1 de este verify) | COMPLIANT |
| | ADDED | `la-fila-de-un-pending-muestra-el-estado-de-su-invitacion` | 3 | COMPLIANT |
| | MODIFIED | `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia` | 9 | COMPLIANT |
| `identity-provisioning` | ADDED | `borrar-un-pending-no-bloquea-su-login-con-self-service` | 2 | COMPLIANT |
| | MODIFIED | `revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist` | 7 | COMPLIANT |
| `secrets-config` | ADDED | `la-configuracion-de-invitaciones-viaja-por-el-configmap-y-se-embarca-inerte` | 4 | COMPLIANT |
| `user-invitations` (nueva) | ADDED | `el-envio-de-invitaciones-se-embarca-inerte-detras-de-un-flag` | 5 | COMPLIANT |
| | ADDED | `el-contenido-de-la-invitacion-es-fijo-y-escapa-los-nombres` | 4 | COMPLIANT |
| | ADDED | `el-envio-es-best-effort-y-ocurre-despues-del-commit` | 4 | COMPLIANT |
| | ADDED | `el-adapter-de-ses-tiene-techo-de-tiempo-y-errores-cerrados` | 5 | COMPLIANT |
| | ADDED | `el-estado-de-invitacion-vive-en-la-fila-del-usuario` | 3 | COMPLIANT |
| | ADDED | `el-reenvio-solo-va-a-un-pending-y-al-email-de-su-fila` | 5 | COMPLIANT |
| | ADDED | `el-reenvio-se-limita-por-ventana-deslizante` | 5 | COMPLIANT |
| | ADDED | `los-registros-de-invitacion-nunca-contienen-emails` | 3 (+1 de este verify) | COMPLIANT |
| | ADDED | `el-permiso-ses-existe-solo-si-se-configura-y-solo-para-el-remitente` | 3 | COMPLIANT |
| **Total** | 17 ADDED, 6 MODIFIED, 0 REMOVED | **23** | **136** | **23/23** |

## Coherencia con el design

| decisión | evidencia | resultado |
|---|---|---|
| D1 datos: migración `c8d9e0f1a2b3` a mano, 3 columnas con CHECK, sin GRANT nuevo, downgrade a `b7c8d9e0f1a2` | `test_user_invitation_migration.py` (4 tests, up/down en testcontainer) | OK |
| D2 máquina de estados: desactivar mueve `tokens_valid_from`, reactivar vuelve a `pending`/`active` por `idp_subject` | `test_users_lifecycle.py`, `test_identity_provisioning.py`; piso con `GREATEST` tras RISK-001 | OK |
| D3 errores con `code` cerrado, extensiones ausentes, `Retry-After` en los 429 | `test_rfc7807_handlers.py`; mutante M34 muerto | OK |
| D4 throttle por ventana deslizante en la fila; los fallidos cuentan | `test_invitation_throttle.py`, `test_users_invitation.py`; RELIABILITY-001/002 cerrados con tests sobre el SQL | OK |
| D5 rutas `DELETE /users/{id}`, `PUT …/deactivation`, `POST …/invitation`, `GET` con `invitations_enabled` | `test_users_router.py`, `test_users_lifecycle.py`, `test_users_invitation.py`; fila nueva en `DESTRUCTIVE_ROUTE_INVENTORY` | OK |
| D6 dominio: último `@`, `casefold`, igualdad exacta; antes del duplicado; también en el reenvío | `test_email_domain.py`; mutantes M1a, M1b, M2, M3, M4 muertos | OK |
| D7 envío best-effort después del commit, techo de 8 s, errores cerrados, logs sin email | `test_ses_invitation_mailer.py`, `test_invitation_logging_pii.py` (logger raíz real, no `caplog`) | OK |
| D8 infra inerte: statement IAM condicionado y acotado al remitente, claves del chart vacías | `test_iam_ses_wiring.py`, `test_invitation_chart_wiring.py`; `terraform validate` rc 0 en los gates | OK |
| D9 frontend: modal por estado, confirmaciones, resultados tardíos atados al intento, timeouts sin invitar a reintentar | `EditUserModal`, `NewUserModal`, hooks, `invitationLine`, `userActionErrors`; RESILIENCE-001 y RELIABILITY-003 cerrados | OK |
| D10 retiro de `DeactivateUserModal` | test borrado; 8.2: `DeactivateUserModal`, `DeactivateUserTarget`, `mountedRef` con 0 menciones normativas en `openspec/specs/` | OK |
| D11 testing: nombres exactos de la spec, integración obligatoria, mutación en guards | 136/136 escenarios con verificador; mutación final 60 mutantes | OK |
| Riesgo aceptado RISK-002 (borrar y recrear un `pending` reinicia el cupo) | `design.md` §Riesgos aceptados, aceptado por el usuario el 2026-10-23 | OK (aceptado, sin código) |

## Tareas

Fases 1-8 todas marcadas. 7.5 (este verify) se marca en este mismo commit. Quedan `- [ ]` solo **9.1** y
**9.2**, en la "Fase 9 — Pasos manuales (usuario, fuera del ciclo)": responder el checklist SES y seguir
el runbook en dev, y probar la UI en dev con el flag apagado. No son tareas de implementación: el cambio
se embarca inerte por diseño, y encender el envío está registrado como **U-03** en
`docs/planning/pendientes.md` (W3).

## Ledger (`reviews/ledger.md`)

4R completo (`risk`, `resilience`, `reliability`, `readability`), 0 severos, refuter ninguno. 9 filas
WARNING/SUGGESTION: RISK-001, RESILIENCE-001, RELIABILITY-001/002/003, READABILITY-001 y
READABILITY-002/003/004 `verified`; RISK-002 **aceptado** por el usuario; READABILITY-005 fuera de
alcance (orden de locks ya fijado por test). Una transacción de corrección (`76f7a1ec..e59c54ee`, 8
unidades, 30 mutantes muertos), un validador acotado con veredicto `approve` sin filas nuevas. Estado
terminal `approved`. **Sin receipt nativo** (espejo, W1).

## Pendientes (`docs/planning/pendientes.md`)

- **U-02** (UAT-54779) y **P-11**: `- [x]` bajo `## Cerrados`, cerrados 2026-10-23 por este cambio.
- **U-03** "Encender el envío de invitaciones en dev": `- [ ]` bajo `## UAT`, abierto, apunta al runbook
  SES.

## Hallazgos

### CRITICAL

Ninguno.

### WARNING

- **W1**: sin receipt nativo de review (los lineages de este repo nunca pasan de la génesis). La
  aprobación descansa en el ledger espejo. Limitación conocida, no bloquea por sí sola.
- **W2**: sin coverage por archivo cambiado: las suites completas corrieron sin coverage (regla del
  repo) y los dirigidos tampoco lo miden. La unidad de cobertura es la mutación: corrección **30
  mutantes muertos**; mutación final **60 mutantes: 54 muertos, 3 sobrevivientes muertos con 2 tests
  nuevos, 3 equivalentes razonados sobre el código (M5, M6, M20), 0 inválidos**, con sha256 de
  reversión verificado en 60/60.
- **W3**: 9.1 y 9.2 quedan abiertos a propósito (pasos manuales del usuario, fuera del ciclo). El envío
  real no se probó contra SES: el primer punto a verificar al encenderlo es `ses:FromAddress` contra el
  remitente con nombre visible (`invitation_sender_name`), tal como lo registra U-03.

### SUGGESTION

- **S1**: el control de citas de este verify y `check-spec-citations.py` difieren en el tratamiento de
  los nombres viejos citados junto al nuevo (3 casos): el script no los reporta como no resueltos nuevos
  porque ya existen en los specs principales. Si en algún momento se quiere un conteo estricto, marcar
  esos nombres históricos con una forma que el checker excluya.

## Strict TDD

| check | resultado | detalle |
|---|---|---|
| Evidencia TDD reportada | SÍ | 6 tablas RED/GREEN en `apply-progress.md` (B1, B2a, B2b, B3, B4 y corrección post-4R), espejadas en las secciones "Evidencia" de `tasks.md`; apply-progress en Engram #3314 |
| Todas las tareas con tests | SÍ | cada unidad de B1-B4 y de la corrección nombra sus tests; 1.7 declara los tests de fijación con RED observado por ruta inexistente; los gates, 8.x y 7.x no son unidades de código |
| RED confirmado (tests existen) | SÍ | los 159 verificadores citados existen; RED por aserción (rc=1), nunca por colección (rc=2), según las tablas |
| GREEN confirmado (tests pasan) | SÍ | 324 + 30 backend y 314 + 35 frontend en PASSED a HEAD; 0 skipped en backend con `KB_REQUIRE_INTEGRATION=1` |
| Triangulación | SÍ | dominios con 5 formas de email; los 8 `code` parametrizados; desactivación en active/pending/no-op/self/permiso/concurrencia; resultados tardíos en resolve y reject; throttle en los dos bordes (función pura y SQL) |
| Red de seguridad en archivos modificados | SÍ | baseline previo declarado en B3 (tests de chart/config existentes, 76 passed) y B4 (11 archivos de usuarios, 193 passed y 2 fallos preexistentes de `usersWireContract` explicados por el contrato de B2b); en B1 las regresiones existentes nombradas por la spec (MODIFIED) corrieron verdes junto a los RED |

**Capas**: backend unit 200 tests en 13 archivos; backend integración (testcontainers Postgres) 124
tests en 5 archivos, más 30 de los 3 archivos sin cambios; frontend: unit puro (`invitationLine`,
`userActionErrors`, `textSearch`, `usersFilter`, `usersSort`, `userSubject`, `usersWireContract`),
hooks con `renderHook` y componentes/página con Testing Library, 314 tests en 23 archivos más 35 de
guards. E2E: ningún spec de `tests/e2e` cambia (sin rutas nuevas); `typecheck:e2e` rc 0.

**Calidad de aserciones**: en los 42 archivos de test agregados o modificados, 0 tautologías
(`expect(true|false|1).toBe`, `assert True`), 0 `toBeDefined()`. Mocks contra aserciones: el máximo es
`users-page.test.tsx` con 9 `vi.mock` contra 100 `expect`; ningún archivo supera mocks > 2× aserciones.
`test_settings_invitation_email.py` tiene 2 `assert` en 5 tests porque 3 usan `pytest.raises(...,
match=...)` con un mensaje específico por cláusula. Los tests de logs leen el **logger raíz real** (un
`.info`→`.debug` muere). **0 CRITICAL, 0 WARNING.**

**Coverage por archivo cambiado**: no aplica (W2).

## Siguiente

`sdd-archive`: fusionar los 6 deltas (crear `openspec/specs/user-invitations/spec.md`; ADDED al final y
MODIFIED por reemplazo en los otros cinco, diff de cada bloque MODIFIED contra el principal antes de
reemplazar), notas "Creado por"/"Modificado por", y probar que el gate de citas sigue en rc 0 sin no
resueltas nuevas. Push y PR son del usuario; no hay receipt nativo que validar (W1).
