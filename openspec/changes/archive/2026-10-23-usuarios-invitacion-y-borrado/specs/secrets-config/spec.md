# Delta for secrets-config

Base: `openspec/specs/secrets-config/spec.md`. Carril **Grande**. Fuente: `design.md` D8.

`configmaps-config-no-sensible` no enumera las claves de `mobeats-kb-app-config` más allá del `kid`
(brecha previa declarada en su propio `Previously`), así que sigue verdadero: este delta **agrega** un
requirement y no modifica aquél.

## ADDED Requirements

### Requirement: la-configuracion-de-invitaciones-viaja-por-el-configmap-y-se-embarca-inerte

Los cinco settings de invitación —`INVITATION_EMAIL_ENABLED`, `INVITATION_SENDER`,
`INVITATION_SENDER_NAME`, `SES_REGION`, `SES_CONFIGURATION_SET`— MUST llegar al backend por el
ConfigMap `mobeats-kb-app-config`, desde `appConfig.*`, y MUST NOT viajar por ningún Secret: ninguno es
sensible, y el acceso a SES es por identidad de la carga de trabajo (IRSA), sin credenciales.
`values.yaml` y `values-dev.yaml` MUST embarcar `invitationEmailEnabled: false` y el resto vacío.

#### Scenario: las cinco claves están en el ConfigMap de la app

- **GIVEN** `charts/mobeats-kb/templates/configmaps.yaml`
- **WHEN** se buscan las cinco variables
- **THEN** cada una está cableada en `mobeats-kb-app-config`
- _Verificación pytest (unit):_ `test_invitation_settings_are_wired_in_the_app_configmap` — a crear (parametrizado por variable, molde `test_drive_chart_wiring.py`)

#### Scenario: ningún setting de invitación viaja por Secret

- **GIVEN** `charts/mobeats-kb/templates/secrets.yaml`
- **WHEN** se buscan las cinco variables
- **THEN** ninguna aparece
- _Verificación pytest (unit):_ `test_no_invitation_setting_travels_by_secret` — a crear

#### Scenario: todo setting de invitación de Settings está cableado

- **GIVEN** los settings de invitación declarados en `api/settings.py`
- **WHEN** se comparan contra el chart
- **THEN** no hay ninguno sin cablear
- _Verificación pytest (unit):_ `test_every_invitation_setting_of_settings_py_is_wired_in_the_chart` — a crear

#### Scenario: el chart se embarca con el envío apagado

- **GIVEN** `values.yaml` y `values-dev.yaml`
- **WHEN** se leen las claves `appConfig` de invitación
- **THEN** `invitationEmailEnabled` es `false` y las otras cuatro son `""` en los dos archivos
- _Verificación pytest (unit):_ `test_invitation_settings_ship_disabled_in_values_and_values_dev` — a crear
