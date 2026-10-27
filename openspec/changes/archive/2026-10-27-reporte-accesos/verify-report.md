# Verify report — `reporte-accesos`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 1
suggestions: 0
requirements: 4/4
scenarios: 14/14
test_command: pytest dirigido con KB_REQUIRE_INTEGRATION=1 --no-cov (cita de la evidencia de apply); suite completa del backend por chunks
test_exit_code: 0
build_command: ruff check . && ruff format --check . && mypy src && lint-imports && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
```

Esta verificación **cita** evidencia medida por el orquestador y no re-corre la suite.

- Carril: **Medio** (capability nueva de operación `access-report`, de solo lectura; sin migración, sin
  cambio de auth ni de RLS, sin cambio de comportamiento de producción). Rama
  `test/matriz-acceso-retrieval`. Apply `1c0d563a`, delta y tareas `b5adefae`, runbook y S-01 parte B
  `3badd539`, ledger espejo `4bf9fca4`. Modo: Strict TDD, store híbrido.
- Artefactos: `specs/access-report/spec.md` (capability nueva, 4 requirements), `tasks.md` (8/8 hechas),
  `reviews/ledger.md`.
- Código nuevo: paquete `apps/backend/src/mobeats_kb/infrastructure/ops/access_report/` (`core`, `loader`,
  `render`, `cli`, `__main__`).

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 1 WARNING (W1 receipt nativo), 0 SUGGESTION.

## Evidencia medida

| gate | resultado |
|---|---|
| Tests nuevos | 29: 22 unitarios en `apps/backend/tests/unit/test_access_report.py`, 7 de integración en `apps/backend/tests/integration/test_access_report.py` contra Postgres real bajo `mobeats_app`; `KB_REQUIRE_INTEGRATION=1`, 0 salteados |
| Mutación M1 | el loader ignora las filas Admin: rc=1, 2 failed; revertido, sha256 verificado |
| Mutación M2 | `docs` cuenta todas las fuentes en vez de las `completed`: rc=1, 2 failed; revertido, sha256 verificado |
| Código de producción existente | sin cambios (el reporte reutiliza `resolve_access`) |
| `ruff check` / `ruff format --check` | rc=0 / rc=0 |
| `mypy src` | rc=0 (247 archivos) |
| `lint-imports` | rc=0 |
| `task ci:validate` | rc=0 |
| Suite completa del backend (`KB_REQUIRE_INTEGRATION=1 --no-cov`, en `4bf9fca4`) | 3992 recolectados: 3991 passed, 1 skip deliberado preexistente (`test_e2e_auto_instrumentation.py:495`), 0 failed; 3 chunks secuenciales rc 0/0/0 |
| `python scripts/check-spec-citations.py` | antes del archivado rc=0, 2272 citas, 27 no resueltas (baseline); después rc=0, 2301 citas, 27 no resueltas |

## Contradicciones con el brief resueltas en apply

- El GUC `app.current_user_id` no hace falta: las seis tablas que lee el reporte se aíslan solo por
  organización; lo fija `test_report_tables_have_no_user_axis_policy`.
- Un Admin con Nivel recibe la unión de filas Admin y de Nivel, igual que producción (reutiliza
  `resolve_access`).
- Se agregó el nombre de la colección a la salida.
- Sección "Reporte de accesos" en `docs/setup/admin-content-grants-runbook.md`.

## Spec compliance (4 requirements, 14 escenarios)

| requirement | escenarios | verificadores | resultado |
|---|---|---|---|
| `reporte-de-solo-lectura-por-org-explicita` | 5 | `test_cli_rejects_invalid_org_id`, `test_cli_requires_org_id`, `test_cli_format_defaults_to_text_and_accepts_json`, `test_loader_transaction_rejects_writes`, `test_report_tables_have_no_user_axis_policy`, `test_org_without_areas_exits_non_zero`, `test_module_entrypoint_runs_with_app_database_url` | COMPLIANT |
| `la-resolucion-es-la-de-produccion` | 3 | `test_level_subject_reaches_only_its_level_rows`, `test_admin_row_reaches_admin_grants_for_every_admin_user`, `test_admin_with_level_reaches_union_of_admin_and_level_rows`, `test_user_without_level_reaches_nothing`, `test_unclassified_collection_is_excluded_from_reach`, `test_reach_counts_only_indexed_sources`, `test_report_against_real_postgres_matches_seeded_scene` (M1 y M2 muertos) | COMPLIANT |
| `secciones-salida-y-observaciones-objetivas` | 4 | `test_text_compacts_public_in_every_area`, `test_text_compacts_to_public_only_when_nothing_else`, `test_text_lists_every_area_when_public_is_missing_somewhere`, `test_report_text_output_compacts_and_lists_observations`, `test_text_output_has_all_sections_in_spanish`, `test_json_output_carries_all_sections`, `test_flag_unclassified_collection`, `test_flag_sensitivity_jump_without_public`, `test_flag_user_without_area_level`, `test_flag_sources_not_yet_indexed`, `test_no_flags_on_a_clean_scene`, `test_report_ordering_is_deterministic` | COMPLIANT |
| `sin-emails-en-el-reporte` | 2 | `test_report_model_has_no_email_field`, `test_users_query_does_not_select_email`, `test_report_output_never_contains_email` | COMPLIANT |

Los 29 nombres resuelven con `def` en `apps/backend/tests` (1 archivo cada uno, grep sin truncar). Cada
marcador `_Verificación pytest:_` nombra un solo test, así que el gate de citas indexa los 29 (+29).

## Hallazgos

- **W1** (WARNING): sin receipt nativo de review; la aprobación descansa en el ledger espejo
  (`reviews/ledger.md`, 1 lente risk, Opus `high`, ledger vacío explícito, `approved`). Limitación
  conocida del repo. Alcance declarado por el lente: revisó el árbol de trabajo en `3badd539`; el cuerpo
  de los tests unitarios solo se grepeó por nombres.
