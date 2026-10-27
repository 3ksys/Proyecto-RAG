# Delta for user-invitations

Base: `openspec/specs/user-invitations/spec.md`. Carril **Chico** (configuración de dev, sin
migración, sin capability nueva, sin auth/RLS). Cierra la parte de configuración de U-03
(`docs/planning/pendientes.md`).

**Por qué.** La regla "dev embarca las tres variables vacías" fijaba un estado, no un invariante: al
encender el envío en dev se vuelve falsa, y lo que de verdad hay que proteger es otra cosa — que el
permiso IAM (`dev.tfvars`) y el flag del chart (`values-dev.yaml`) sean **coherentes**. Una
incoherencia no la detecta `terraform validate` ni el validador de settings: aparece en runtime como
`AccessDeniedException` en cada envío. La base (defaults del root y del módulo) sigue vacía.

**Ajuste no normativo aplicado junto con este delta** (párrafo `## Purpose`, que no es un
requirement): "Se embarca inerte" pasa a decir que la **base** se embarca inerte y que dev lo enciende
por configuración.

## MODIFIED Requirements

### Requirement: el-permiso-ses-existe-solo-si-se-configura-y-solo-para-el-remitente

El módulo IAM MUST declarar las variables `ses_identity_arn`, `ses_configuration_set_arn` y
`ses_from_address`, vacías por defecto. Con `ses_identity_arn` vacía, la política del backend MUST NOT
contener ningún statement de SES. Con ella configurada, MUST contener exactamente un statement
`SesSendInvitation` que permite solo `ses:SendEmail` sobre la identidad (y el configuration set si
está configurado), **condicionado** a `ses:FromAddress` igual a `ses_from_address`. Una identidad
configurada con remitente vacío MUST fallar en el plan.

El root MUST declarar las tres variables vacías por defecto y MUST pasarlas al `module "iam"`. Un
entorno MAY encender el envío por configuración; `envs/dev.tfvars` MAY configurarlas. Si
`values-dev.yaml` tiene `invitationEmailEnabled: true`, entonces:

- `invitationSender` MUST contener `@` y MUST ser igual a `ses_from_address` de `envs/dev.tfvars`
  (según la documentación de AWS la condición compara la dirección sola, sin nombre visible
  —clave aparte `ses:FromDisplayName`—; se confirma en el primer envío);
- `ses_identity_arn` MUST tener la forma `arn:aws:ses:<región>:<cuenta>:identity/<identidad>`, donde
  `<identidad>` es el dominio del remitente, un dominio padre de él, o la dirección misma, y
  `<cuenta>` MUST ser la cuenta del rol IRSA del backend (la anotación
  `eks.amazonaws.com/role-arn` de `serviceAccount` en `values-dev.yaml`);
- `sesRegion` MUST ser no vacía e igual a la región del ARN de la identidad;
- `sesConfigurationSet` y `ses_configuration_set_arn` MUST estar los dos vacíos, o el ARN MUST
  terminar en `configuration-set/<sesConfigurationSet>`, con región igual a `sesRegion` y cuenta
  igual a la del rol IRSA.

Con el flag de `values-dev.yaml` apagado, las variables de `envs/dev.tfvars` MAY quedar vacías.

(Previously: `envs/dev.tfvars` MUST embarcar las tres vacías; verificado por
`test_dev_tfvars_ships_the_ses_variables_empty`.)

#### Scenario: sin identidad no hay statement de SES

- **GIVEN** el módulo IAM
- **WHEN** se lee su política del backend
- **THEN** el statement `SesSendInvitation` es dinámico sobre `ses_identity_arn` vacía → ninguna instancia
- _Verificación pytest (unit):_ `test_iam_ses_statement_exists_only_when_the_identity_arn_is_set` (textual, molde `test_drive_chart_wiring.py`); y `terraform validate` en gates

#### Scenario: el statement se acota al remitente y a SendEmail

- **GIVEN** el módulo IAM
- **WHEN** se lee el statement `SesSendInvitation`
- **THEN** su única acción es `ses:SendEmail`, lleva la condición `ses:FromAddress` y una precondición rechaza identidad sin remitente
- _Verificación pytest (unit):_ `test_iam_ses_statement_is_conditioned_on_the_from_address`

#### Scenario: la configuración de invitaciones de dev es coherente entre Terraform y el chart

- **GIVEN** `envs/dev.tfvars` y `charts/mobeats-kb/values-dev.yaml`
- **WHEN** el flag de dev está prendido
- **THEN** el remitente del chart es igual a `ses_from_address`, la región del chart es la del ARN de la identidad, la cuenta del ARN es la del rol IRSA del backend, la identidad cubre el dominio del remitente y el configuration set coincide en nombre, región y cuenta; y en cualquier caso el root declara las tres variables vacías por defecto y las pasa al módulo `iam`
- _Verificación pytest (unit):_ `test_dev_invitation_config_is_coherent_between_tfvars_and_chart` (`apps/backend/tests/unit/test_iam_ses_wiring.py`) — (Previously: `test_dev_tfvars_ships_the_ses_variables_empty`)
