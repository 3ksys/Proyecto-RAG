# Verify report — `texto-invitacion`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 1
suggestions: 1
requirements: 1/1
scenarios: 5/5
test_command: pytest dirigido con KB_REQUIRE_INTEGRATION=1 --no-cov (cita de la evidencia de apply); suite completa del backend por chunks
test_exit_code: 0
build_command: ruff check . && ruff format --check . && mypy src && lint-imports && python scripts/check-spec-citations.py
build_exit_code: 0
```

Esta verificación **cita** evidencia medida por el orquestador y no re-corre la suite.

- Carril: **Chico** (cambio de copy, sin migración, sin capability nueva, sin auth/RLS). Rama
  `fix/texto-invitacion`. Apply `db0b986e`, delta `4178e3c4`. Modo: Strict TDD, store híbrido.
- Artefactos: `specs/user-invitations/spec.md` (1 MODIFIED), `tasks.md` (5/5 hechas), `reviews/ledger.md`.

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 1 WARNING (W1 receipt nativo), 1 SUGGESTION (RELIABILITY-001, info).

## Evidencia medida

| gate | resultado |
|---|---|
| pytest dirigido (`KB_REQUIRE_INTEGRATION=1 --no-cov`) | 72 passed, rc=0 |
| Mutación | quitar `html.escape` del nombre y, por separado, del link: `test_invitation_message_escapes_name_and_link_in_html` en rojo (rc=1, fallo de aserción real); revertido con `cp`, hash verificado |
| `ruff check` / `ruff format --check` | rc=0 / rc=0 (544 archivos) |
| `mypy src` | rc=0 (241 archivos) |
| `lint-imports` | 3 kept, 0 broken |
| Suite completa del backend | 260 archivos, 3873 recolectados: 3872 passed, 1 skip deliberado preexistente (`test_e2e_auto_instrumentation.py:495`, OpenSearch sin auto-instrumentor OTel), 0 failed, 0 errors; todos los chunks rc=0 |
| `python scripts/check-spec-citations.py` | antes del archivado rc=1 (3 citas nuevas sin resolver por los nombres viejos); después rc=0, 2269 citas, 27 no resueltas (baseline) |

## Spec compliance (1 requirement MODIFIED, 5 escenarios)

| escenario | verificador | resultado |
|---|---|---|
| asunto y cuerpo exactos | `test_invitation_message_has_the_exact_subject_text_and_html` | COMPLIANT |
| sin nombre, el saludo cae a `Hola:` | `test_invitation_message_falls_back_to_a_bare_hola` | COMPLIANT |
| un nombre con espacios se recorta | `test_invitation_message_strips_the_name_it_keeps` | COMPLIANT |
| nombre o URL con HTML no inyectan marcado | `test_invitation_message_escapes_name_and_link_in_html` (mutante muerto) | COMPLIANT |
| la HTML no carga recursos remotos | `test_invitation_message_html_has_no_remote_resources` | COMPLIANT |

Los cinco nombres resuelven con `def` en `apps/backend/tests` (1 archivo cada uno).

## Hallazgos

- **W1** (WARNING): sin receipt nativo de review; la aprobación descansa en el ledger espejo
  (`reviews/ledger.md`, 1 lente reliability, `approved`). Limitación conocida del repo.
- **RELIABILITY-001** (SUGGESTION, info): el nombre hostil del test de escape no contiene comillas, así
  que un mutante `quote=False` sobre el nombre sobrevive; no es explotable (nodo de texto).

### Observaciones / seguimiento (no bloquean)

- Pendiente post-deploy: un envío real para ver el copy nuevo en una bandeja real. No forma parte de
  este verify.
