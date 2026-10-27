# Verify report — `encender-invitaciones-dev`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 2
suggestions: 0
requirements: 2/2
scenarios: 7/7
test_command: cita de la evidencia de apply/corrección (pytest dirigido, 30 passed) y de la verificación operativa en dev del 2026-10-26/27; no se re-midió
test_exit_code: 0
build_command: ruff check . && ruff format --check . && terraform fmt/init/validate && helm template && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
```

Los hashes de salida no se registran: esta verificación **cita** evidencia medida por el orquestador y
por el usuario el 2026-10-26/27 y no re-corre nada.

- Carril: **Chico** con 4R (el cambio habilita un permiso IAM). Origen: **U-03**
  (`docs/planning/pendientes.md`). Rama `chore/encender-invitaciones-dev`, mergeada a `dev` en
  `72103e54`. Modo: Strict TDD, store híbrido.
- Artefactos: `specs/user-invitations/spec.md` (1 MODIFIED), `specs/secrets-config/spec.md` (1 MODIFIED),
  `tasks.md`, `reviews/ledger.md`.

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 2 WARNING (W1 receipt nativo, W2 coverage por archivo; limitaciones conocidas del repo),
0 SUGGESTION.

## Evidencia operativa en dev (medida 2026-10-26/27)

| paso | resultado |
|---|---|
| `plan:dev` sobre `dev` @`72103e54` | Agregó únicamente el statement `SesSendInvitation` a `mobeats-kb-dev-backend-irsa`: `ses:SendEmail`, condición `ses:FromAddress = no-reply@kb.tekiio.mobeats.io`, recurso `arn:aws:ses:us-east-1:828876761290:identity/kb.tekiio.mobeats.io`. El plan traía además **5 updates de deriva de AWS ajenos al cambio** (4 builds de add-ons de EKS y release de AMI del node group 20261019 a 20261023), porque los add-ons se declaran sin versión fija y la AMI sale del parámetro SSM recomendado; se aplicaron juntos |
| `apply:dev` | `0 added, 6 changed, 0 destroyed`; roll del node group 13m32s |
| `deploy:dev` | revisión 105, imagen `dev-72103e54`, migración OK, api/worker/frontend rolled out |
| Envío real, 2026-10-27 10:55 (hora local) | Usuario creado desde la UI: la UI mostró "Le enviamos una invitación" y la fila "Invitación enviada el 27/10". Mail entregado en 4 s a la **bandeja de entrada** (no spam) |
| Encabezados | `From: Tekiio Base de Conocimiento <no-reply@kb.tekiio.mobeats.io>`; SPF pass; DKIM pass (`d=kb.tekiio.mobeats.io` y `amazonses.com`); DMARC pass. Acentos del cuerpo correctos; el link apunta a `rag-kb-dev` |
| Reenvío antes de 60 s | `POST /users/{id}/invitation` devolvió **429** |

**Primer chequeo del runbook cerrado:** el nombre visible no entra en conflicto con la condición
`ses:FromAddress` (el envío no falló con `AccessDeniedException`); no hace falta el fallback
`invitationSenderName: ""`. Queda confirmado empíricamente lo que el spec afirmaba según la
documentación de AWS.

## Spec compliance (2 requirements MODIFIED, 7 escenarios)

| requirement | escenario | verificador | resultado |
|---|---|---|---|
| `el-permiso-ses-existe-solo-si-se-configura-y-solo-para-el-remitente` | sin identidad no hay statement de SES | `test_iam_ses_statement_exists_only_when_the_identity_arn_is_set` | COMPLIANT |
| | el statement se acota al remitente y a SendEmail | `test_iam_ses_statement_is_conditioned_on_the_from_address`; confirmado en `plan:dev` | COMPLIANT |
| | la configuración de dev es coherente entre Terraform y el chart | `test_dev_invitation_config_is_coherent_between_tfvars_and_chart` (8 mutaciones muertas por aserción: M1-M5 y MA-MC) | COMPLIANT |
| `la-configuracion-de-invitaciones-viaja-por-el-configmap-y-se-embarca-inerte` | las cinco claves están en el ConfigMap | `test_invitation_settings_are_wired_in_the_app_configmap` | COMPLIANT |
| | ningún setting viaja por Secret | `test_no_invitation_setting_travels_by_secret` | COMPLIANT |
| | todo setting de `settings.py` está cableado | `test_every_invitation_setting_of_settings_py_is_wired_in_the_chart` | COMPLIANT |
| | la base del chart se embarca apagada | `test_invitation_settings_ship_disabled_in_base_values` | COMPLIANT |

Gate de citas: `python scripts/check-spec-citations.py` → OK (2268 citas, 27 en baseline), registrado en
`tasks.md`. Pytest dirigido de la corrección: 30 passed; `ruff`, `terraform validate`, `helm template` y
`task ci:validate` en rc=0 (ver `tasks.md`).

## Ledger (`reviews/ledger.md`)

4R (risk, resilience, reliability, readability), una pasada cada lente. Hallazgos severos: ninguno.
Cuatro WARNING: RELIABILITY-001, READABILITY-001 y READABILITY-002 `verified`; **RESILIENCE-001
aceptado por el usuario** (permiso y flag en el mismo commit, sin gate que obligue `apply:dev` antes de
`deploy:dev`; documentado en el runbook con su contención). Una transacción de corrección, un validador
acotado `approve`. Estado terminal `approved`. **Sin receipt nativo** (espejo, W1).

## Hallazgos

### CRITICAL

Ninguno.

### WARNING

- **W1**: sin receipt nativo de review (los lineages de este repo nunca pasan de la génesis). La
  aprobación descansa en el ledger espejo. Limitación conocida.
- **W2**: sin coverage por archivo; la unidad de cobertura es la mutación (8 mutantes muertos por
  aserción, y el hueco de C1 se demostró con tres mutaciones que pasaban contra el test viejo).

### Observaciones (no son defectos de este cambio)

- El copy del mail lo cambia el cambio abierto `texto-invitacion`; el texto verificado en el envío real
  es el vigente al momento de `deploy:dev`.
- La deriva de AWS (add-ons sin versión fija, AMI por SSM) volverá a aparecer en cada `plan` mientras no
  se fijen las versiones.
