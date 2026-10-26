# Ledger congelado — encender-invitaciones-dev

> **Espejo, NO es un receipt.** Registro no autoritativo escrito por el orquestador. No existe cadena
> nativa de review para este cambio (los lineages de este repo nunca pasan de la génesis) y un receipt
> escrito a mano está prohibido. Ningún gate (pre-PR, release) puede validar contra este archivo.

- Operación: review posterior al apply, carril Chico **con 4R** (habilita un permiso IAM: los cambios de
  permisos llevan 4R a cualquier tamaño). Target `179b38c9..6158180f`.
- Lentes: `risk`, `resilience`, `reliability`, `readability`; una pasada cada uno, Opus, effort `high`,
  en un mismo mensaje. Hallazgos severos: **ninguno**. Refuter: ninguno.

| id | ubicación | severidad | claim | estado |
|---|---|---|---|---|
| RISK | — | — | Ledger vacío: el grant queda en `ses:SendEmail` sobre una sola identidad y condicionado al remitente exacto | — |
| RELIABILITY-001 | `tests/unit/test_iam_ses_wiring.py` | WARNING | El test de coherencia descartaba la cuenta del ARN y no validaba región/cuenta del configuration set | verified |
| READABILITY-001 | `docs/setup/invitaciones-ses-runbook.md` | WARNING | Títulos y encabezado afirmaban que dev estaba vacío y apagado | verified |
| READABILITY-002 | runbook, U-03, `values-dev.yaml` | WARNING | El riesgo del nombre visible vs `ses:FromAddress` faltaba en los pasos pendientes | verified |
| RESILIENCE-001 | `values-dev.yaml` + `dev.tfvars` | WARNING | Flag e IAM en el mismo commit; ningún gate fuerza `apply:dev` antes de `deploy:dev` | **aceptado** por el usuario (runbook) |

- Transacción de corrección: **una**, `118f83bd..f333f1f7` (5 commits), 3 mutantes muertos.
- Validador acotado: **uno**. Veredicto `approve`, sin filas nuevas.
- Estado terminal: `approved`.
