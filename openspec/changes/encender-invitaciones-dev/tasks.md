# Tasks — encender-invitaciones-dev

Carril **Chico**: sin migración, sin capability nueva, sin auth/RLS. Cierra la parte de configuración
de U-03 (`docs/planning/pendientes.md`). Fuente de qué clave va dónde:
`docs/setup/invitaciones-ses-runbook.md`. Spec delta: `specs/user-invitations/spec.md` y
`specs/secrets-config/spec.md` de este directorio.

Valores (decididos con el usuario; identidad SES creada el 2026-10-23, verificación pendiente):
cuenta `828876761290`, región `us-east-1`, identidad `kb.tekiio.mobeats.io`, remitente
`no-reply@kb.tekiio.mobeats.io`, nombre visible `Tekiio Base de Conocimiento`, sin configuration set.

## Tareas

- [x] 1. Configuración de dev: `infra/terraform/envs/dev.tfvars` (`ses_identity_arn`,
  `ses_from_address`; `ses_configuration_set_arn = ""`) y `charts/mobeats-kb/values-dev.yaml`
  (`invitationEmailEnabled: true`, remitente, nombre visible, `sesRegion: "us-east-1"`,
  `sesConfigurationSet: ""`). La base (`values.yaml`, defaults del root y del módulo) no se toca.
- [x] 2. RED: con la configuración nueva, los dos tests que fijaban "dev inerte" fallan por la razón
  correcta (tabla abajo).
- [x] 3. Reemplazar la regla "dev embarca vacío" por una regla de COHERENCIA:
  `test_dev_invitation_config_is_coherent_between_tfvars_and_chart` (reemplaza a
  `test_dev_tfvars_ships_the_ses_variables_empty`, conserva la aserción root → `module "iam"`) y
  `test_invitation_settings_ship_disabled_in_base_values` (reemplaza a
  `test_invitation_settings_ship_disabled_in_values_and_values_dev`, solo `values.yaml`).
- [x] 4. Probar que el test nuevo puede fallar: mutaciones (tabla abajo), revertidas con copia desde
  backup y sha256 verificado.
- [x] 5. Spec: delta `MODIFIED` de los dos requirements, aplicado también a `openspec/specs/` (el gate
  de citas escanea solo `openspec/specs/`, y el verificador citado cambió de nombre). Se quitan las
  marcas "— a crear" de las líneas tocadas. Barrido de `openspec/specs/` sin truncar: no queda otro
  texto normativo que diga que dev embarca apagado/vacío.
- [x] 6. Runbook: sección "Estado en dev". `pendientes.md`: avance de U-03, que sigue ABIERTO.
- [x] 7. Gates (abajo).

## RED / GREEN

| Paso | Test | Resultado | Mensaje |
|---|---|---|---|
| RED (config nueva, tests viejos) | `test_dev_tfvars_ships_the_ses_variables_empty` | FAILED | `ses_identity_arn MUST embarcarse vacia en dev.tfvars: ['"arn:aws:ses:us-east-1:828876761290:identity/kb.tekiio.mobeats.io"']` |
| RED (config nueva, tests viejos) | `test_invitation_settings_ship_disabled_in_values_and_values_dev[values-dev.yaml]` | FAILED | `assert True is False` |
| RED (resumen) | los dos archivos | 2 failed, 10 passed | — |
| GREEN | `test_iam_ses_wiring.py` + `test_invitation_chart_wiring.py` reescritos | 11 passed | — |

## Mutaciones sobre `test_dev_invitation_config_is_coherent_between_tfvars_and_chart`

Cada mutación con `assert count == 1` sobre el texto reemplazado y `sha256` distinto tras aplicarla;
revertida con copia desde un backup tomado inmediatamente antes, `sha256` igual al original en las cinco.

| # | Mutación | rc | Aserción que la mata |
|---|---|---|---|
| M1 | `invitationSender` del chart → `otro@kb.tekiio.mobeats.io` | 1 | `invitationSender ('otro@…') != ses_from_address ('no-reply@…'): la condicion ses:FromAddress lo rechaza` |
| M2 | `sesRegion` → `us-west-2` | 1 | `sesRegion ('us-west-2') != region del ARN de la identidad ('us-east-1')` |
| M3 | región del ARN en `dev.tfvars` → `us-west-2` | 1 | `sesRegion ('us-east-1') != region del ARN de la identidad ('us-west-2')` |
| M4 | identidad del ARN → `identity/otro.mobeats.io` | 1 | `la identidad 'otro.mobeats.io' no cubre al remitente 'no-reply@kb.tekiio.mobeats.io'` |
| M5 | `sesRegion` → `""` | 1 | `sesRegion vacia con el flag prendido` |

rc=1 (fallo de aserción), no 2 (error de colección): las cinco mueren por la aserción nombrada.

## Gates

- `ruff check .` → All checks passed; `ruff format --check .` → 544 files already formatted.
- pytest dirigido (todo `tests/unit` que nombra `values-dev`, `dev.tfvars` o `invitation`, más
  `test_drive_chart_wiring.py`, `test_values_dev_observability.py`, `test_settings_invitation_email.py`):
  **219 passed**.
- `infra/terraform` como `.gitlab/ci/infra.yml`: `fmt -recursive -check` rc=0;
  `init -backend=false -input=false` rc=0; `validate` → Success (2 warnings de deprecación
  preexistentes en el módulo `s3_raw`, ajenos al cambio). `validate` no lee `dev.tfvars`: la
  precondición identidad ⇒ remitente se evalúa en `plan:dev`.
- `helm template charts/mobeats-kb -f charts/mobeats-kb/values-dev.yaml`: el ConfigMap
  `mobeats-kb-app-config` renderiza `INVITATION_EMAIL_ENABLED: "true"`,
  `INVITATION_SENDER: "no-reply@kb.tekiio.mobeats.io"`,
  `INVITATION_SENDER_NAME: "Tekiio Base de Conocimiento"`, `SES_REGION: "us-east-1"`,
  `SES_CONFIGURATION_SET: ""` y `FRONTEND_ORIGIN: "https://rag-kb-dev.tekiio.mobeats.io"`. Sin
  `values-dev.yaml` (base): `INVITATION_EMAIL_ENABLED: "false"`, `SES_REGION: ""`.
- Validador de settings (`apps/backend/src/mobeats_kb/api/settings.py`,
  `_require_coherent_invitation_email`: `@` en el remitente, `ses_region` no vacía, `frontend_origin`
  `https://`) ejecutado sobre el `appConfig` de `values-dev.yaml` → acepta; control con
  `ses_region=""` → rechaza.
- `python scripts/check-spec-citations.py` → OK, ninguna cita nueva sin resolver (2268 citas, 27 en
  baseline). `task ci:validate` → rc=0.

## Fuera de alcance (operador, runbook "Estado en dev")

Identidad Verified, estado de sandbox, `plan:dev`/`apply:dev`, `deploy:dev` + reinicio del api,
envío real de prueba. Ninguno se ejecutó desde este cambio.

## Corrección post-4R

Una transacción de corrección sobre el ledger congelado del 4R (sin hallazgos nuevos). Un commit por
unidad; base `118f83bd`.

- [x] C1. **RELIABILITY-001** (WARNING): el test de coherencia descartaba la cuenta del ARN de la
  identidad y no miraba región ni cuenta del ARN del configuration set. Ahora, con el flag prendido,
  la cuenta del ARN de la identidad MUST ser la del rol IRSA (`serviceAccount.annotations`
  `eks.amazonaws.com/role-arn` de `values-dev.yaml`, leído del mismo YAML), y si hay configuration
  set su ARN MUST tener la región de `sesRegion` y esa misma cuenta. Spec delta y principal
  actualizados con el mismo diff. Commit `d6242f52`.
- [x] C2. **READABILITY-001** (WARNING): la nota inicial del runbook y los encabezados de "Qué se
  configura" afirmaban `dev.tfvars` vacío y `values-dev.yaml` apagado. Las tablas describen ahora qué
  clave va dónde; el estado de dev vive solo en "Estado en dev". Commit `dad10676`.
- [x] C3. **"Estado en dev"** con lo verificado en la consola de SES el 2026-10-26 (identidad Verified,
  DKIM y MAIL FROM Successful, DMARC publicado `p=none`, cuenta fuera de sandbox 50.000/24 h y 14/s,
  Healthy) y los pasos de operador en orden: merge → `plan:dev` (MUST agregar solo
  `SesSendInvitation`) → `apply:dev` → `deploy:dev` → rotación de pods → envío real. U-03 actualizado,
  sigue ABIERTO. Commit `5bd51b39`.
- [x] C4. **RESILIENCE-001** (WARNING) — **ACEPTADO por el usuario**: el permiso y el flag viajan en el
  mismo commit y ningún gate de CI obliga a `apply:dev` antes de `deploy:dev`. Documentado en el
  runbook como riesgo aceptado, con la contención (el usuario igual se crea; el Admin ve la copia de
  fallo con el link, `NewUserModal.tsx`; línea WARNING con `aws_code`; solo dev) y la regla de
  operador "`apply:dev` antes de cualquier `deploy:dev` tras el merge". Sin cambio de código. Commit
  `5bd51b39`.
- [x] C5. **READABILITY-002** (WARNING): el riesgo del nombre visible contra `ses:FromAddress` pasa a
  ser el **primer chequeo** del envío real (runbook "Estado en dev" y "Verificación"; U-03), con cómo
  detectarlo (`aws_code=AccessDeniedException` en la línea WARNING del api, `last_error` en
  `GET /users`) y el fallback `invitationSenderName: ""` ("Limitaciones conocidas"). Comentario junto a
  `invitationSenderName` en `values-dev.yaml`. Las afirmaciones "compara la dirección sola" (comentario
  de `values-dev.yaml`, docstring del test, paréntesis del spec delta y principal) citan ahora la
  documentación de AWS (clave aparte `ses:FromDisplayName`) y quedan a confirmar en el primer envío.
  Commit `77e6ba87`.

### RED / GREEN de C1

| Paso | Qué | rc | Resultado |
|---|---|---|---|
| RED | las tres mutaciones de abajo contra el test VIEJO | 0, 0, 0 | 1 passed cada una: el hueco existía |
| GREEN | `test_iam_ses_wiring.py` con las aserciones nuevas, config real | 0 | 3 passed |

### Mutaciones de C1

Harness con backup por copia tomado inmediatamente antes de cada mutación, `count == 1` sobre el texto
reemplazado, `sha256` distinto tras aplicarla, reversión por copia y `sha256` igual al original.

| # | Mutación | rc | Aserción que la mata |
|---|---|---|---|
| MA | cuenta del ARN de la identidad en `dev.tfvars` → `828876761291` | 1 | `cuenta del ARN de la identidad ('828876761291') != cuenta del rol IRSA ('828876761290')` |
| MB | configuration set en los dos lados, ARN en `us-west-2` | 1 | `region del ARN del configuration set ('us-west-2') != sesRegion ('us-east-1')` |
| MC | configuration set en los dos lados, ARN en la cuenta `111111111111` | 1 | `cuenta del ARN del configuration set ('111111111111') != cuenta del rol IRSA ('828876761290')` |
| CTRL | configuration set coherente (`us-east-1`, `828876761290`) en los dos lados | 0 | — (pasa: la rama nueva acepta el caso válido) |

### Gates de la corrección

- `ruff check .` → All checks passed; `ruff format --check .` → 544 files already formatted.
- pytest dirigido (`test_iam_ses_wiring.py`, `test_invitation_chart_wiring.py`,
  `test_drive_chart_wiring.py`, `test_values_dev_observability.py`,
  `test_settings_invitation_email.py`) → **30 passed**.
- `helm template charts/mobeats-kb -f charts/mobeats-kb/values-dev.yaml` rc=0: renderiza
  `INVITATION_EMAIL_ENABLED: "true"`, `INVITATION_SENDER`, `INVITATION_SENDER_NAME`,
  `SES_REGION: "us-east-1"`, `SES_CONFIGURATION_SET: ""`.
- `python scripts/check-spec-citations.py` → OK (2268 citas, 27 en baseline). `task ci:validate` → rc=0.
