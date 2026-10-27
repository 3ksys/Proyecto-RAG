# Delta for secrets-config

Base: `openspec/specs/secrets-config/spec.md`. Carril **Chico**. Acompaña al delta de
`user-invitations` de este mismo cambio.

**Por qué.** "`values.yaml` y `values-dev.yaml` MUST embarcar el envío apagado" deja de ser verdadero
cuando dev lo enciende. La **base** del chart (`values.yaml`) sigue apagada: es el default de todo
entorno que no lo encienda a propósito. La coherencia de `values-dev.yaml` con el permiso IAM la fija
`user-invitations` (`el-permiso-ses-existe-solo-si-se-configura-y-solo-para-el-remitente`).

El nombre del requirement se conserva (`...-se-embarca-inerte`): sigue describiendo la base, y
renombrarlo obligaría a un REMOVED + ADDED sin cambio de contrato.

## MODIFIED Requirements

### Requirement: la-configuracion-de-invitaciones-viaja-por-el-configmap-y-se-embarca-inerte

Los cinco settings de invitación —`INVITATION_EMAIL_ENABLED`, `INVITATION_SENDER`,
`INVITATION_SENDER_NAME`, `SES_REGION`, `SES_CONFIGURATION_SET`— MUST llegar al backend por el
ConfigMap `mobeats-kb-app-config`, desde `appConfig.*`, y MUST NOT viajar por ningún Secret: ninguno es
sensible, y el acceso a SES es por identidad de la carga de trabajo (IRSA), sin credenciales.
`values.yaml` (la base) MUST embarcar `invitationEmailEnabled: false` y el resto vacío. Un archivo de
values de entorno MAY encender el envío; para `values-dev.yaml` la coherencia con el permiso IAM la fija
el requirement `el-permiso-ses-existe-solo-si-se-configura-y-solo-para-el-remitente` de
`user-invitations`.

(Previously: `values.yaml` y `values-dev.yaml` MUST embarcar `invitationEmailEnabled: false` y el resto
vacío; verificado por `test_invitation_settings_ship_disabled_in_values_and_values_dev`.)

#### Scenario: las cinco claves están en el ConfigMap de la app

- **GIVEN** `charts/mobeats-kb/templates/configmaps.yaml`
- **WHEN** se buscan las cinco variables
- **THEN** cada una está cableada en `mobeats-kb-app-config`
- _Verificación pytest (unit):_ `test_invitation_settings_are_wired_in_the_app_configmap` (parametrizado por variable, molde `test_drive_chart_wiring.py`)

#### Scenario: ningún setting de invitación viaja por Secret

- **GIVEN** `charts/mobeats-kb/templates/secrets.yaml`
- **WHEN** se buscan las cinco variables
- **THEN** ninguna aparece
- _Verificación pytest (unit):_ `test_no_invitation_setting_travels_by_secret`

#### Scenario: todo setting de invitación de Settings está cableado

- **GIVEN** los settings de invitación declarados en `api/settings.py`
- **WHEN** se comparan contra el chart
- **THEN** no hay ninguno sin cablear
- _Verificación pytest (unit):_ `test_every_invitation_setting_of_settings_py_is_wired_in_the_chart`

#### Scenario: la base del chart se embarca con el envío apagado

- **GIVEN** `values.yaml`
- **WHEN** se leen las claves `appConfig` de invitación
- **THEN** `invitationEmailEnabled` es `false` y las otras cuatro son `""`
- _Verificación pytest (unit):_ `test_invitation_settings_ship_disabled_in_base_values` (`apps/backend/tests/unit/test_invitation_chart_wiring.py`) — (Previously: `test_invitation_settings_ship_disabled_in_values_and_values_dev`, que exigía lo mismo también de `values-dev.yaml`)
