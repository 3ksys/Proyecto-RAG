# Runbook — habilitar el envío de invitaciones por SES (dev)

> **Qué se ejecutó y qué no.** El cambio `usuarios-invitacion-y-borrado` embarca el envío
> **inerte en la base**: flag apagado en `values.yaml` y variables SES vacías por defecto en
> Terraform (sin ningún permiso de SES en el rol del backend). Un entorno lo enciende por
> configuración; dev lo hace con el cambio `encender-invitaciones-dev`, y lo que hay cargado y lo
> que falta está **solo** en "Estado en dev". Lo verificado desde el repositorio: `terraform
> validate` del stack, `helm template` (sin `values-dev.yaml` las cinco claves renderizan
> `"false"`/`""`), los tests textuales `apps/backend/tests/unit/test_iam_ses_wiring.py` y
> `test_invitation_chart_wiring.py`, y el adapter de SES contra un cliente `sesv2` simulado. **Los
> pasos de este runbook que tocan AWS los ejecuta el operador**; desde el repositorio no se ejecutó
> ninguno.

## Estado en dev

- **Identidad SES** (creada el 2026-10-23; estado verificado en la consola de SES el 2026-10-26):
  dominio `kb.tekiio.mobeats.io`, cuenta `828876761290`, región `us-east-1` (la del cluster).
  Identidad **Verified**; DKIM **Successful** (Easy DKIM, RSA_2048); MAIL FROM personalizado
  `mail.kb.tekiio.mobeats.io` **Successful**; registro DMARC **publicado en Route 53** (`p=none`).
- **Cuenta SES fuera de sandbox** (acceso de producción: 50.000 envíos por 24 h, 14 por segundo) y
  con estado de salud **Healthy**, verificado el 2026-10-26. Por eso la limitación de sandbox de
  "Limitaciones conocidas" hoy no aplica a dev.
- **Valores cargados por el cambio `encender-invitaciones-dev`** (U-03): en `envs/dev.tfvars`,
  `ses_identity_arn = "arn:aws:ses:us-east-1:828876761290:identity/kb.tekiio.mobeats.io"`,
  `ses_from_address = "no-reply@kb.tekiio.mobeats.io"` y `ses_configuration_set_arn = ""`; en
  `values-dev.yaml`, `invitationEmailEnabled: true`, el mismo remitente,
  `invitationSenderName: "Tekiio Base de Conocimiento"`, `sesRegion: "us-east-1"` y
  `sesConfigurationSet: ""`. La coherencia entre los dos archivos la fija el test
  `test_dev_invitation_config_is_coherent_between_tfvars_and_chart`.
- **Pasos de operador** (ejecutados el 2026-10-26/27; el orden sigue vigente para otros entornos):
  1. Merge de la rama `chore/encender-invitaciones-dev` a `dev`.
  2. Revisar el **`plan:dev`**: MUST **agregar** únicamente el statement `SesSendInvitation` a la
     política del rol `mobeats-kb-dev-backend-irsa` (paso 1.2). Cualquier otro cambio: no seguir.
  3. **`apply:dev`** (paso 1.3).
  4. **Recién después**, `deploy:dev` (paso 2).
  5. Confirmar que los pods del api **rotaron**: el tag de imagen cambia en cada commit, así que el
     deploy los rota; si no, reiniciarlos (paso 2.3).
  6. Un **envío de prueba** real (sección "Verificación"). **Primer chequeo**: que el nombre visible
     (`Tekiio Base de Conocimiento <no-reply@kb.tekiio.mobeats.io>`) no choque con la condición
     `ses:FromAddress`; si choca, fallback `invitationSenderName: ""` (ver "Verificación").
- **Envío real verificado el 2026-10-27** en dev: alta desde la UI, mail entregado en 4 s a la bandeja
  de entrada (no spam), `From: Tekiio Base de Conocimiento <no-reply@kb.tekiio.mobeats.io>`, SPF, DKIM
  y DMARC en pass. **El nombre visible NO choca con `ses:FromAddress`**: el primer chequeo quedó cerrado
  y no hace falta el fallback `invitationSenderName: ""`. El reenvío antes de 60 s devolvió 429.
- **Riesgo aceptado — el permiso y el flag viajan en el mismo commit** (RESILIENCE-001, aceptado por
  el usuario el 2026-10-26). Ningún gate de CI obliga a correr `apply:dev` antes de `deploy:dev`: si
  el deploy va primero, el flag queda prendido sin permiso y cada alta falla con
  `AccessDeniedException`. **Contención**: el usuario igual se crea (201) con `invitation.status =
  "failed"`; el Admin ve la copia de fallo con el link para compartirlo a mano; el api deja una línea
  WARNING `invitation_send_failed` con `aws_code=AccessDeniedException`; y el alcance es solo dev.
  **Regla de operador: `apply:dev` antes de cualquier `deploy:dev` tras el merge.** Si el orden se
  invirtió, correr `apply:dev` y reintentar desde "Reenviar invitación" (cada envío fallido cuenta
  para el límite de 5 por 24 h).

## Cuándo aplica

Cuando el dueño de la cuenta AWS haya respondido el checklist de abajo y se quiera que el alta de
un usuario (`POST /users`) y el botón "Reenviar invitación" manden un mail real. Hasta entonces el
backend usa el mailer deshabilitado: el alta responde `invitation.status = "disabled"` y la UI
muestra la copia de siempre ("avisale que ingrese con su cuenta de Google…").

Encenderlo requiere **dos cosas, en este orden**, y ninguna alcanza sola:

1. **El permiso**: el statement IAM `SesSendInvitation` en el rol IRSA del backend
   (`mobeats-kb-dev-backend-irsa`), que existe solo si `ses_identity_arn` no está vacía.
2. **El flag**: `invitationEmailEnabled: true` en `values-dev.yaml`, con remitente y región.

Con el flag prendido y sin permiso, cada envío falla con `AccessDeniedException` (la UI dice "No
pudimos enviar la invitación"). Con el permiso y el flag apagado no pasa nada: es el estado inerte.

## Prerrequisitos — checklist SES (respuestas del dueño de la cuenta)

Fuente: `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/explore.md` §Q1.

| # | Pregunta | Para qué se usa la respuesta |
|---|---|---|
| 1 | Account id donde está SES habilitado (¿es `828876761290`?) | Si es OTRA cuenta, este runbook no alcanza: hace falta un rol cross-account, que el cambio no implementa |
| 2 | Región de SES | `sesRegion`, y la región de los ARNs (identidades y sandbox son por región) |
| 3 | Identidad verificada (dominio o dirección), remitente exacto y nombre visible | `ses_identity_arn`, `ses_from_address` = `invitationSender`, `invitationSenderName` |
| 4 | Estado de DKIM, SPF (MAIL FROM) y DMARC del dominio remitente | Sin ellos el mail llega a spam o lo rechaza el receptor; no lo detecta ningún log del backend |
| 5 | ¿Cuenta en sandbox? | En sandbox solo se envía a direcciones verificadas (ver "Limitaciones conocidas") |
| 6 | Cuota de envío (por segundo / por 24 h) | Un rechazo por cuota aparece como `throttled` |
| 7 | Configuration set existente, y si publica bounce/complaint/delivery | `ses_configuration_set_arn` y `sesConfigurationSet` (opcionales) |
| 8 | Permiso para que el Terraform de este stack agregue el statement al rol `mobeats-kb-dev-backend-irsa` | Sin él, `apply:dev` no puede aplicar el paso 1 |
| 9 | ¿Alguna SCP de la organización que restrinja SES? | Una SCP deniega aunque el statement exista: el síntoma es `AccessDeniedException` igual |

## Qué se configura

Las dos tablas dicen **qué clave va dónde y con qué forma**, no qué valor tiene hoy cada entorno:
los valores cargados en dev están en "Estado en dev".

**Terraform** — `infra/terraform/envs/dev.tfvars`:

| Variable | Valor | Ejemplo de forma |
|---|---|---|
| `ses_identity_arn` | ARN de la identidad verificada (respuesta 3) | `arn:aws:ses:us-east-1:828876761290:identity/tekiio.mobeats.io` |
| `ses_configuration_set_arn` | ARN del configuration set (respuesta 7), o `""` | `arn:aws:ses:us-east-1:828876761290:configuration-set/<nombre>` |
| `ses_from_address` | Remitente exacto, **solo la dirección** (sin nombre visible) | `no-reply@tekiio.mobeats.io` |

Con `ses_identity_arn` configurada y `ses_from_address` vacía, el plan **falla** a propósito (una
precondición en `aws_iam_role_policy.backend`): sería un permiso condicionado a un remitente vacío.

**Chart** — `charts/mobeats-kb/values-dev.yaml`, bloque `appConfig`:

| Clave | Valor | Variable de entorno del backend |
|---|---|---|
| `invitationEmailEnabled` | `true` | `INVITATION_EMAIL_ENABLED` |
| `invitationSender` | **la misma dirección** que `ses_from_address` | `INVITATION_SENDER` |
| `invitationSenderName` | nombre visible (respuesta 3), puede quedar `""` | `INVITATION_SENDER_NAME` |
| `sesRegion` | región de SES (respuesta 2) | `SES_REGION` |
| `sesConfigurationSet` | **nombre** (no ARN) del configuration set, o `""` | `SES_CONFIGURATION_SET` |

`invitationSender` y `ses_from_address` MUST coincidir: el permiso está condicionado a
`ses:FromAddress = ses_from_address`, y un remitente distinto se rechaza con `AccessDeniedException`.

El backend **no arranca** con `invitationEmailEnabled: true` si `invitationSender` no tiene `@`, si
`sesRegion` está vacía o si `frontendOrigin` no es `https://` (el link del mail apuntaría a
`localhost`). En dev, `frontendOrigin` ya es `https://rag-kb-dev.tekiio.mobeats.io`.

Ninguna de estas claves es un secreto: el acceso a SES es por IRSA, sin credenciales. No van al
Secret ni a Secrets Manager.

## Pasos

### 1. Permiso (Terraform, por el pipeline)

1. Editar `infra/terraform/envs/dev.tfvars` con las tres variables y commitear a una rama; merge a
   `dev` por MR (el job `infra:validate` corre en el MR).
2. El push a `dev` dispara **`plan:dev`** automático (`.gitlab/ci/infra.yml`). Revisar el diff:
   el único cambio esperado es **un update in-place de
   `module.iam.aws_iam_role_policy.backend`** que agrega el statement `SesSendInvitation` con
   `ses:SendEmail` y la condición `ses:FromAddress`. Si el plan muestra cualquier otro cambio, no
   seguir sin entenderlo.
3. Correr **`apply:dev`** (manual, ▶️). La confirmación es el propio apply:
   `module.iam.aws_iam_role_policy.backend` modificado, sin errores. (El módulo expone
   `ses_send_enabled`, pero el root no lo re-exporta: no aparece en el `terraform output` del
   final del job.)

El orden importa: **el permiso va antes que el flag**. Al revés, cada alta entre los dos pasos
gasta un envío fallido (cuenta para el límite de 5 por 24 h del usuario).

### 2. Flag (chart, por el deploy)

1. Editar el bloque `appConfig` de `values-dev.yaml` (tabla de arriba) y mergear a `dev`.
2. Correr **`deploy:dev`** (manual, `.gitlab/ci/deploy.yml`).
3. Confirmar que los pods del api se reiniciaron. **Reloader no está instalado** y el chart no
   tiene anotación de checksum del ConfigMap, así que un cambio SOLO de values no reinicia nada
   (`get_settings()` está cacheado: un pod vivo nunca ve el valor nuevo). El deploy cambia el tag
   de imagen y eso suele rotar los pods; si no rotaron, reiniciarlos desde CloudShell:

   ```bash
   apps/backend/scripts/kubectl-dev.sh rollout restart deploy/mobeats-kb-api -n mobeats-kb-dev
   ```

4. Confirmar que el api arrancó: si el validador de settings rechaza la configuración, el pod
   queda en `CrashLoopBackOff` con un error que nombra la clave (remitente sin `@`, región vacía,
   origen no `https://`).

   ```bash
   apps/backend/scripts/kubectl-dev.sh get pods -n mobeats-kb-dev
   ```

## Verificación — un envío real a una casilla de prueba

Usar una casilla de prueba **del dominio del Workspace** (el alta rechaza otros dominios con 422) a
la que se tenga acceso. Si la cuenta está en sandbox, esa dirección tiene que estar verificada en
SES antes.

**Primer chequeo — el nombre visible contra `ses:FromAddress`.** Con `invitationSenderName` no vacío
el backend manda `FromEmailAddress` como `Tekiio Base de Conocimiento <no-reply@kb.tekiio.mobeats.io>`.
Según la documentación de AWS, la condición `ses:FromAddress` compara la dirección sola (el nombre es
una clave aparte, `ses:FromDisplayName`); se confirma en este primer envío. **Cómo se detecta** si
choca: el alta del paso 1 responde la copia de fallo, `GET /users` trae `last_error = "unexpected"`
en esa fila, y el api deja una línea WARNING `invitation_send_failed: … aws_code=AccessDeniedException`
(logger `mobeats_kb.invitations`). **Fallback**: `invitationSenderName: ""` en `values-dev.yaml` →
`deploy:dev` → confirmar el reinicio (paso 2.3); el backend manda la dirección sola (ver
"Limitaciones conocidas"). Descartar antes las otras causas de `AccessDeniedException` de la tabla de
"Cómo leer el resultado".

1. Desde la UI, como Admin, dar de alta la casilla de prueba. Resultado esperado: la copia
   **"Usuario creado. Le enviamos una invitación a {email}."** (`invitation.status = "sent"`).
   Si dice "no pudimos enviar la invitación", ir a "Cómo leer el resultado".
2. Confirmar que el mail llegó (y no a spam: eso es DKIM/SPF/DMARC, respuesta 4). El link lleva a
   `frontendOrigin`.
3. `GET /users` (la tabla de Usuarios de la UI lo usa): la fila `pending` de la casilla trae
   `invitation.last_sent_at` con la hora del envío, `sends_last_24h = 1` y `last_error = null`;
   la respuesta trae `invitations_enabled = true`.
4. Log de auditoría del api: exactamente una línea
   `invitation_sent: … via=post_users outcome=sent error=none message_id=<id>` (logger
   `mobeats_kb.audit`), y una `invitation_sent_via_ses: message_id=<id>` (logger
   `mobeats_kb.invitations`) con el mismo `MessageId`. Se buscan por **evento y por id**, nunca
   por email: los logs no contienen direcciones de mail a propósito.

   ```bash
   apps/backend/scripts/kubectl-dev.sh logs -n mobeats-kb-dev deploy/mobeats-kb-api --tail=500 | grep "invitation_sent"
   ```

5. Reenviar desde el detalle del usuario **dentro de los 60 s**: tiene que responder 429 con la
   copia "Ya enviamos una invitación hace menos de un minuto." y no mandar nada.
6. Pasado el minuto, reenviar: `sent`, y en el log una línea `invitation_sent: … via=resend
   outcome=sent …`.
7. Borrar el usuario de prueba (`pending` → "Eliminar") para no dejar una invitación viva.

## Cómo leer el resultado

El envío nunca rompe el alta: un fallo deja el usuario creado (201) con `invitation.status =
"failed"` y el código en `invitation.last_error` del `GET /users`. El detalle técnico está en una
línea WARNING `invitation_send_failed: error=<código> aws_code=<código AWS> exception=<clase>`
(logger `mobeats_kb.invitations`), que tampoco contiene el email.

| `last_error` | `aws_code` típico | Qué significa | Qué revisar |
|---|---|---|---|
| `unexpected` | `AccessDeniedException` | IAM denegó el envío | Paso 1 aplicado; `invitationSender` = `ses_from_address`; región de `sesRegion` = región del ARN; SCP (respuesta 9); en sandbox, ver "Limitaciones conocidas" |
| `rejected` | `MessageRejected` | SES rechazó el mensaje | En sandbox: destinatario no verificado. Si no: identidad no verificada en esa región |
| `rejected` | `MailFromDomainNotVerifiedException`, `AccountSuspendedException`, `SendingPausedException`, `NotFoundException` | Problema de la identidad, de la cuenta o del configuration set | Respuestas 3, 4 y 7; `sesConfigurationSet` es el NOMBRE, no el ARN |
| `throttled` | `TooManyRequestsException`, `LimitExceededException` | Cuota de SES | Respuesta 6 |
| `timeout` | — | SES no respondió en 8 s | Egress del cluster (NAT); reintentar más tarde |
| `unavailable` | — | Error de red o de conexión con SES | Ídem |
| `unexpected` | otro | Cualquier otra excepción | El `exception=<clase>` de la línea WARNING |

Un envío fallido **cuenta** para el límite de 5 envíos por usuario en 24 h (decisión de producto):
diagnosticar antes de reintentar en serie.

## Recuperación (rollback)

- **Apagar el envío** (inmediato, sin tocar IAM): `invitationEmailEnabled: false` en
  `values-dev.yaml` → `deploy:dev` → confirmar el reinicio del api (paso 2.3). El backend vuelve al
  mailer deshabilitado: el alta responde `disabled` y el botón "Reenviar invitación" desaparece.
- **Quitar el permiso** (opcional, después de apagar): las tres variables `ses_*` a `""` en
  `dev.tfvars` → `plan:dev` (debe mostrar el statement saliendo de
  `aws_iam_role_policy.backend`) → `apply:dev`. Apagar primero: al revés, los envíos entre los dos
  pasos fallan con `AccessDeniedException`.
- **`alembic downgrade` NO es parte del rollback del envío.** La migración del cambio
  (`c8d9e0f1a2b3`) también sostiene el borrado y la desactivación de usuarios; bajarla pierde el
  historial de envíos y no apaga nada que el flag no apague ya.

## Limitaciones conocidas

- **Filtro de IP del frontend.** `explore.md` registró el frontend de dev detrás de
  `alb.ingress.kubernetes.io/inbound-cidrs`; hoy `values-dev.yaml` tiene
  `albInboundCidrs: "0.0.0.0/0"` (sin filtro). Si se restringe a CIDRs, un invitado fuera de ellos
  recibe el mail pero el link no carga: revisar `albInboundCidrs` antes de invitar a gente de
  afuera de la red permitida.
- **Sandbox y permisos del destinatario — sin verificar.** El statement cubre la identidad
  remitente (y el configuration set). Mientras la cuenta esté en sandbox, SES podría además evaluar
  el permiso sobre la identidad verificada del **destinatario**; si la verificación del paso 1 da
  `AccessDeniedException` nombrando un ARN `identity/<destinatario>`, esa es la causa, y la salida
  es pedir acceso de producción a SES (o agregar ese ARN, que el módulo no contempla). No se
  verificó contra AWS.
- **Remitente con nombre visible — sin verificar.** El backend manda `FromEmailAddress` con el
  formato `"Nombre" <direccion>` cuando `invitationSenderName` no está vacío. Según la
  documentación de AWS, la condición IAM `ses:FromAddress` compara la dirección sola (el nombre es
  una clave aparte, `ses:FromDisplayName`); se confirma en el primer envío real. **Fallback**: si el
  envío da `AccessDeniedException` con nombre visible, `invitationSenderName: ""` en
  `values-dev.yaml` → `deploy:dev` → reinicio; el backend manda la dirección sola, que es lo que la
  condición compara.
- **Sin manejo de rebotes.** Un mail que SES acepta y después rebota queda como `sent`: el backend
  no consume eventos de bounce/complaint del configuration set.
- **Mailer cacheado por proceso.** Igual que el resto de los settings: cualquier cambio de estas
  claves exige reiniciar el pod.
