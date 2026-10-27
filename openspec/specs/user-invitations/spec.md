# Spec: user-invitations

> **Capacidad nueva.** No existía `openspec/specs/user-invitations/spec.md`. Origen:
> `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/proposal.md` (ronda de preguntas resuelta) y `design.md` D1, D4, D6, D7, D8, D11 (el design
> manda sobre el proposal donde difieren: C1, C2, C3). Decisiones de producto del usuario: Engram #3309.
> **Alcance:** qué se envía, cuándo, a quién y cuántas veces. Las rutas que disparan el envío
> (`POST /users`, `POST /users/{user_id}/invitation`) fijan su contrato HTTP en `api-endpoints`; el ciclo
> de vida de identidad es de `identity-provisioning`.
> **Modo testing:** Strict TDD. Unit backend con pytest y dobles del mailer; integración con
> testcontainers (Postgres real), `KB_REQUIRE_INTEGRATION=1`. Los tests de logs MUST leer el logger raíz
> real, no `caplog`.
>
> **Producido al archivar `usuarios-invitacion-y-borrado`** (carril Grande, UAT-54779 parte U-02b y
> P-11, archivado el 2026-10-23): copia literal de los requirements del delta
> `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/specs/user-invitations/spec.md`; el encabezado `## ADDED Requirements` pasa a `## Requirements`
> porque este archivo ya no es un delta. Las marcas "a crear" de los verificadores se conservan como en
> el delta: los tests existen y el verify los corrió. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/reviews/ledger.md`, no es un receipt) y trabajo abierto en
> `sdd/usuarios-invitacion-y-borrado/archive-report` (Engram).
>
> **Modificado por `encender-invitaciones-dev`** (carril Chico, U-03, 2026-10-26; aplicado en la rama
> del cambio porque renombra un verificador citado). **Modificó 1**:
> `el-permiso-ses-existe-solo-si-se-configura-y-solo-para-el-remitente` (de "dev embarca vacías" a
> coherencia entre `envs/dev.tfvars` y `values-dev.yaml`); ajusta el párrafo `## Purpose`. Delta:
> `openspec/changes/archive/2026-10-27-encender-invitaciones-dev/specs/user-invitations/spec.md`.

## Purpose

El envío de la invitación es un efecto externo con invariantes propios —remitente, abuso, PII,
entregabilidad— que no son ciclo de vida de identidad ni forma de endpoint. Esta capacidad fija qué
mail se manda a una persona dada de alta como `pending`, cuándo, a qué dirección y cuántas veces, y
cómo se reenvía.

**La base se embarca inerte.** Con la configuración por defecto (`values.yaml` y los defaults de las
variables de Terraform) ningún requirement de este archivo produce un mail: el flag está apagado, el
statement IAM no existe y las claves del chart están vacías. Un entorno lo enciende por configuración
—dev lo hace desde `encender-invitaciones-dev`, en `envs/dev.tfvars` y `values-dev.yaml`—, y aplicar
esa configuración es un paso operativo (runbook `docs/setup/invitaciones-ses-runbook.md`).

## Requirements

### Requirement: el-envio-de-invitaciones-se-embarca-inerte-detras-de-un-flag

El backend MUST exponer el setting `invitation_email_enabled`, **apagado por defecto**, junto a
`invitation_sender`, `invitation_sender_name`, `ses_region` y `ses_configuration_set`, todos vacíos por
defecto. Con el flag apagado el backend MUST componer un mailer **deshabilitado** (`enabled=False`) y
ningún camino MUST invocar el envío: `POST /users` informa `invitation.status="disabled"` y el
reenvío responde 409 `invitations_disabled`.

Con el flag prendido, el arranque MUST fallar (`ValidationError`, nombrando el setting) si el
remitente no contiene `@`, si `ses_region` está vacía o si `frontend_origin` no empieza con
`https://` — sin esa última guarda el mail llevaría un link a `localhost`.

El puerto de envío MUST NOT lanzar nunca: todo resultado es `sent` o `failed` con un código del
conjunto cerrado. Si el mailer deshabilitado fuera invocado igual (defecto de composición), MUST
devolver `failed` con código `unexpected` y registrar un ERROR, sin lanzar.

#### Scenario: los settings de invitación nacen apagados y vacíos

- **GIVEN** un entorno sin ninguna variable de invitación
- **WHEN** se construye `Settings`
- **THEN** `invitation_email_enabled` es falso y los cuatro settings de texto son `""`
- _Verificación pytest (unit):_ `test_invitation_settings_default_to_disabled_and_empty` — a crear

#### Scenario: con el flag prendido, el arranque exige remitente, región y origen https

- **GIVEN** `invitation_email_enabled=true`
- **WHEN** falta el `@` del remitente, o `ses_region` está vacía, o `frontend_origin` es `http://localhost:3000`
- **THEN** cada caso, por separado, falla con `ValidationError` que nombra el setting en falta
- _Verificación pytest (unit):_ `test_invitation_email_enabled_requires_a_sender_with_at_sign`, `test_invitation_email_enabled_requires_a_ses_region`, `test_invitation_email_enabled_requires_an_https_frontend_origin` — a crear

#### Scenario: la composición elige el mailer por el flag

- **GIVEN** el flag apagado y, por separado, prendido con configuración coherente
- **WHEN** se resuelve la dependencia del mailer
- **THEN** con el flag apagado el mailer tiene `enabled=False`; prendido, es el adapter de SES con `enabled=True`
- _Verificación pytest (unit):_ `test_get_invitation_mailer_returns_the_disabled_mailer_when_the_flag_is_off`, `test_get_invitation_mailer_returns_the_ses_mailer_when_the_flag_is_on` — a crear (mutante obligatorio: selección invertida)

#### Scenario: con el flag apagado el alta no intenta enviar

- **GIVEN** el flag apagado y un mailer de prueba que registra cada envío
- **WHEN** `POST /users` crea un usuario
- **THEN** 201 con `invitation.status="disabled"` y el registro de envíos está vacío
- _Verificación pytest (unit):_ `test_post_users_with_the_flag_off_reports_disabled_and_never_sends` — a crear

#### Scenario: el mailer deshabilitado invocado por error no lanza

- **GIVEN** el mailer deshabilitado
- **WHEN** se invoca su envío directamente
- **THEN** devuelve `failed` con código `unexpected`, sin excepción, y emite un registro ERROR
- _Verificación pytest (unit):_ `test_null_invitation_mailer_send_returns_failed_unexpected_without_raising` — a crear

### Requirement: el-contenido-de-la-invitacion-es-fijo-y-escapa-los-nombres

El mensaje de invitación MUST construirse por una función pura a partir del destinatario, el nombre
del destinatario y la URL de la aplicación (`frontend_origin` del entorno). Su contenido MUST ser
exactamente el de la decisión de producto del 2026-10-27:

| Parte | Texto |
|---|---|
| Asunto | `Acceso habilitado a la Base de Conocimiento de Tekiio` |
| Cuerpo | cuatro párrafos separados por una línea en blanco: `Hola {nombre}:` · `Te damos la bienvenida a la Base de Conocimiento de Tekiio. Ya podés empezar a usarla.` · `Para ingresar, entrá a {link} con tu cuenta de Google de Tekiio.` · `El equipo de Tekiio` |

- Destinatario sin nombre (vacío o solo espacios) → el saludo MUST ser `Hola:`. Un nombre no vacío
  MUST recortarse de espacios en los extremos.
- `{link}` MUST ser la URL de la aplicación recibida (`frontend_origin`); MUST NOT estar fija en el código.
- El mensaje MUST NOT nombrar a quien dio de alta al usuario: esa información no es entrada de la
  función (decisión de producto del 2026-10-27).
- MUST incluir una versión de texto plano y una HTML mínima (un `<p>` por párrafo, el link como
  `<a href="{link}">{link}</a>`). La HTML MUST NOT referenciar imágenes ni recursos remotos, y **todo**
  valor interpolado en ella (el nombre del destinatario y el `href` y el texto del link) MUST pasar por
  escape HTML, comillas incluidas.
- El remitente visible MUST salir de `invitation_sender_name` e `invitation_sender`; ningún texto del
  mensaje MUST salir de la petición HTTP.

(Previously: archivado en `openspec/changes/archive/2026-10-27-texto-invitacion/`; el asunto era `Te dieron acceso a la Base de Conocimiento de Tekiio`; el cuerpo era una
sola oración `Hola {nombre}, {admin} te dio acceso a la Base de Conocimiento de Tekiio. Ingresá con tu
cuenta de Google de Tekiio en {link}.`; el saludo sin nombre era `Hola,`; quien da de alta sin nombre
se mostraba como `Un administrador`; y la función recibía también el nombre de quien da de alta.)

#### Scenario: asunto y cuerpo exactos

- **GIVEN** destinatario "Lucía" y `https://kb.example.com`
- **WHEN** se arma el mensaje
- **THEN** el asunto es el de la tabla y el texto plano es `Hola Lucía:`, línea en blanco, `Te damos la bienvenida a la Base de Conocimiento de Tekiio. Ya podés empezar a usarla.`, línea en blanco, `Para ingresar, entrá a https://kb.example.com con tu cuenta de Google de Tekiio.`, línea en blanco, `El equipo de Tekiio`
- **AND** la versión HTML contiene los mismos cuatro párrafos, uno por `<p>`, con el link como `<a href="https://kb.example.com">https://kb.example.com</a>`
- _Verificación pytest (unit):_ `test_invitation_message_has_the_exact_subject_text_and_html`

#### Scenario: sin nombre, el saludo cae a `Hola:`

- **GIVEN** un nombre de destinatario vacío o de solo espacios
- **WHEN** se arma el mensaje
- **THEN** el texto plano empieza con `Hola:` y la HTML contiene `<p>Hola:</p>`
- _Verificación pytest (unit):_ `test_invitation_message_falls_back_to_a_bare_hola`

#### Scenario: un nombre con espacios en los extremos se recorta

- **GIVEN** un nombre de destinatario `  Lucía `
- **WHEN** se arma el mensaje
- **THEN** el saludo es `Hola Lucía:`
- _Verificación pytest (unit):_ `test_invitation_message_strips_the_name_it_keeps`

#### Scenario: un nombre o una URL con HTML no inyectan marcado

- **GIVEN** un destinatario llamado `<script>alert(1)</script>` y una URL `https://x"><script>alert(2)</script>`
- **WHEN** se arma el mensaje
- **THEN** la versión HTML contiene ambos valores escapados, no contiene la forma cruda de ninguno y ninguna etiqueta `<script>`
- _Verificación pytest (unit):_ `test_invitation_message_escapes_name_and_link_in_html` (mutante obligatorio: quitar el escape del nombre y, por separado, el del link)

#### Scenario: la HTML no carga recursos remotos

- **GIVEN** cualquier mensaje armado
- **WHEN** se inspecciona la versión HTML
- **THEN** no contiene `<img`, `src=` ni `url(`
- _Verificación pytest (unit):_ `test_invitation_message_html_has_no_remote_resources`

### Requirement: el-envio-es-best-effort-y-ocurre-despues-del-commit

El envío de una invitación MUST ocurrir **después** de que la transacción que creó o reclamó la fila
confirmó: un mail nunca MUST salir por una fila que no existe. Su resultado MUST NOT cambiar el código
HTTP de la operación que lo originó: un `POST /users` exitoso responde **201 siempre**, con
`invitation.status ∈ {sent, failed, disabled}`.

Un envío fallido MUST registrar su código en `invitation_last_error` con una escritura **guardada por
el instante del reclamo que lo originó**, de modo que el resultado de un envío viejo nunca pise el de
un reclamo posterior. Un error de base al registrar el fallo MUST loguearse y MUST NOT cambiar la
respuesta. Un reclamo nuevo MUST limpiar `invitation_last_error`.

#### Scenario: un mailer que rechaza no convierte el alta en error

- **GIVEN** el flag prendido y un mailer de prueba programado para fallar con `timeout`
- **WHEN** `POST /users` crea un usuario válido
- **THEN** 201, la fila existe `pending`, `invitation.status="failed"` y `invitation_last_error='timeout'`
- _Verificación pytest (integración):_ `test_post_users_with_a_failing_mailer_still_returns_201_with_invitation_failed` — a crear

#### Scenario: un envío aceptado se informa como sent

- **GIVEN** el flag prendido y un mailer de prueba que acepta
- **WHEN** `POST /users` crea un usuario válido
- **THEN** 201 con `invitation.status="sent"`, y el mensaje registrado va al email de la fila creada
- _Verificación pytest (integración):_ `test_post_users_with_an_accepting_mailer_returns_201_sent_to_the_row_email` — a crear

#### Scenario: el mail sale cuando la fila ya está confirmada

- **GIVEN** un mailer de prueba que, al ser invocado, busca la fila por otra conexión
- **WHEN** `POST /users` crea el usuario
- **THEN** la otra conexión ya ve la fila en el momento del envío
- _Verificación pytest (integración):_ `test_post_users_sends_only_after_the_row_is_committed` — a crear

#### Scenario: el resultado de un envío viejo no pisa el de un reclamo posterior

- **GIVEN** un reclamo en `T1` cuyo envío falla recién después de un reclamo nuevo en `T2`
- **WHEN** se registra el fallo del envío de `T1`
- **THEN** `invitation_last_error` sigue `NULL` (el de `T2`), porque la escritura está guardada por `T1`
- _Verificación pytest (integración):_ `test_a_stale_send_result_does_not_overwrite_a_later_claim` — a crear (mutante obligatorio: quitar la guarda)

### Requirement: el-adapter-de-ses-tiene-techo-de-tiempo-y-errores-cerrados

El adapter de SES MUST enviar por la API `sesv2` con el remitente formateado (nombre y dirección, UTF-8),
un único destinatario, contenido simple con texto y HTML en UTF-8, y `ConfigurationSetName` **solo** si
`ses_configuration_set` no está vacío. MUST acotar cada envío con timeouts cortos de conexión y lectura,
a lo sumo dos intentos, y un **techo total de 8 s**.

Todo error MUST traducirse a un código del conjunto **cerrado** `timeout | rejected | throttled |
unavailable | unexpected`, que es también el único conjunto que admite la columna
`invitation_last_error`:

| Origen | Código |
|---|---|
| Timeout de conexión, de lectura o del techo total | `timeout` |
| No se pudo alcanzar el endpoint | `unavailable` |
| `MessageRejected`, `MailFromDomainNotVerifiedException`, `AccountSuspendedException`, `SendingPausedException`, `NotFoundException` | `rejected` |
| `TooManyRequestsException`, `LimitExceededException` | `throttled` |
| Cualquier otro error o excepción | `unexpected` |

#### Scenario: los argumentos del envío son exactos

- **GIVEN** un cliente SES de prueba que registra la llamada
- **WHEN** el adapter envía con `ses_configuration_set` configurado y, por separado, vacío
- **THEN** la llamada lleva remitente, destinatario y contenido UTF-8 esperados; en el segundo caso la clave `ConfigurationSetName` está **ausente**
- _Verificación pytest (unit):_ `test_ses_mailer_sends_the_exact_send_email_kwargs`, `test_ses_mailer_omits_configuration_set_name_when_empty` — a crear

#### Scenario: cada error de AWS cae en su código cerrado

- **GIVEN** un cliente SES de prueba que lanza cada error de la tabla
- **WHEN** el adapter envía
- **THEN** devuelve `failed` con el código de su fila, sin lanzar
- _Verificación pytest (unit):_ `test_ses_mailer_maps_each_aws_error_to_its_closed_code` — a crear (parametrizado)

#### Scenario: una excepción inesperada no se escapa del adapter

- **GIVEN** un cliente SES de prueba que lanza una excepción arbitraria
- **WHEN** `POST /users` dispara el envío
- **THEN** el adapter devuelve `failed`/`unexpected` y la respuesta es 201, nunca 500
- _Verificación pytest (unit):_ `test_ses_mailer_maps_an_unexpected_exception_to_failed_unexpected` — a crear (mutante obligatorio: quitar el catch-all)

#### Scenario: un SES colgado se corta en el techo total

- **GIVEN** un cliente SES de prueba que nunca responde
- **WHEN** el adapter envía
- **THEN** devuelve `failed`/`timeout` sin esperar más allá del techo
- _Verificación pytest (unit):_ `test_ses_mailer_total_ceiling_returns_timeout` — a crear

#### Scenario: la base rechaza un código fuera del conjunto cerrado

- **GIVEN** la migración aplicada
- **WHEN** se escribe `invitation_last_error='boom'`
- **THEN** Postgres rechaza la escritura por `users_invitation_last_error_check`
- _Verificación pytest (integración):_ `test_invitation_last_error_check_rejects_a_code_outside_the_closed_set` — a crear

### Requirement: el-estado-de-invitacion-vive-en-la-fila-del-usuario

La tabla `users` MUST ganar tres columnas: `invitation_last_sent_at` (nullable),
`invitation_recent_sends` (lista de instantes, `NOT NULL`, vacía por defecto, con a lo sumo **5**
elementos garantizados por `CHECK`) e `invitation_last_error` (nullable, conjunto cerrado). La
migración MUST NOT otorgar privilegio alguno sobre ellas a `mobeats_identity`, cuyo `GRANT` es por
columna (`mobeats-identity-rol-de-lectura-pre-guc`). El `downgrade` MUST volver explícitamente a
`b7c8d9e0f1a2`, con la **pérdida declarada** del historial de envíos. `status` no cambia.

#### Scenario: la migración sube y baja a la revisión explícita

- **GIVEN** una base en `b7c8d9e0f1a2`
- **WHEN** se aplica la migración y después `downgrade b7c8d9e0f1a2`
- **THEN** las tres columnas aparecen con sus defaults y luego desaparecen, sin error
- _Verificación pytest (integración):_ `test_user_invitation_migration_upgrades_and_downgrades_to_b7c8d9e0f1a2` — a crear

#### Scenario: la base no admite más de cinco envíos registrados

- **GIVEN** la migración aplicada
- **WHEN** se escriben seis instantes en `invitation_recent_sends`
- **THEN** Postgres rechaza la escritura por `users_invitation_recent_sends_max_check`
- _Verificación pytest (integración):_ `test_invitation_recent_sends_check_rejects_more_than_five` — a crear

#### Scenario: el rol de identidad no lee el estado de invitación

- **GIVEN** la migración aplicada
- **WHEN** se consulta `has_column_privilege('mobeats_identity', 'users', <columna>, 'SELECT')` para las tres
- **THEN** las tres respuestas son falsas
- _Verificación pytest (integración):_ `test_mobeats_identity_has_no_privilege_on_the_invitation_columns` — a crear

### Requirement: el-reenvio-solo-va-a-un-pending-y-al-email-de-su-fila

Reenviar una invitación MUST estar permitido solo para un usuario `pending`, y el destinatario MUST ser
**siempre** el email guardado en la fila: la petición MUST NOT poder elegir ni alterar el destinatario.
La regla de dominio (`api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin`)
MUST aplicarse también al reenvío, contra el email de la fila: un `pending` viejo de un dominio fuera
de `google_workspace_hds` MUST NOT recibir invitaciones, aunque la fila se conserve (decisión 4 del
usuario: la regla no toca filas existentes).

La respuesta MUST exponer solo el resultado (`sent` o `failed`) y, si falló, un código del conjunto
cerrado: **nunca** el mensaje ni la respuesta cruda de SES, que pueden contener la dirección.

#### Scenario: el reenvío va al email de la fila

- **GIVEN** un `pending` con email `ana@tekiio.com` y un mailer de prueba que registra
- **WHEN** se reenvía su invitación
- **THEN** 200 con `sent`, y el único mensaje registrado va a `ana@tekiio.com`
- _Verificación pytest (integración):_ `test_resend_invitation_sends_to_the_email_of_the_row` — a crear

#### Scenario: un cuerpo con otra dirección no cambia el destinatario

- **GIVEN** un `pending` con email `ana@tekiio.com`
- **WHEN** se reenvía con un cuerpo `{"email": "otro@tekiio.com"}`
- **THEN** ningún mensaje va a `otro@tekiio.com`
- _Verificación pytest (integración):_ `test_resend_invitation_ignores_any_recipient_in_the_request` — a crear

#### Scenario: un usuario que no está pending no recibe reenvíos

- **GIVEN** un usuario `active` y otro `inactive`
- **WHEN** se reenvía la invitación de cada uno
- **THEN** 409 `user_not_pending` y ningún envío
- _Verificación pytest (integración):_ `test_resend_invitation_to_a_non_pending_user_returns_409_and_sends_nothing` — a crear (mutante obligatorio: quitar `status='pending'` del reclamo)

#### Scenario: un pending fuera de dominio no recibe reenvíos

- **GIVEN** un `pending` preexistente con email `x@gmail.com` y `google_workspace_hds=("tekiio.com",)`
- **WHEN** se reenvía su invitación
- **THEN** 422 `email_domain_not_allowed`, ningún envío y la fila intacta
- _Verificación pytest (integración):_ `test_resend_invitation_outside_the_workspace_domains_returns_422_and_keeps_the_row` — a crear

#### Scenario: un fallo de SES no expone su respuesta cruda

- **GIVEN** un mailer de prueba que falla con `rejected`
- **WHEN** se reenvía la invitación
- **THEN** la respuesta lleva `failed` y `rejected`, y ningún campo contiene el email ni texto de SES
- _Verificación pytest (integración):_ `test_resend_invitation_failure_exposes_only_the_closed_code` — a crear

### Requirement: el-reenvio-se-limita-por-ventana-deslizante

Cada envío —el del alta y cada reenvío— MUST **reclamarse** en la fila antes de enviarse, en una sola
escritura condicional que solo afecta a un `pending` que cumple los dos límites:

- **60 s** entre envíos: no se reclama si el último fue hace menos de 60 s.
- **5 envíos en las últimas 24 h**, ventana **deslizante** exacta (no un contador con ventana fija).

Los envíos **fallidos cuentan** para los dos límites, incluido el del alta (decisión aceptada por el
usuario el 2026-10-22): el límite es anti-abuso y vale cualquiera sea el resultado. El alta con el
flag prendido cuenta como 1 de 5. Un reclamo rechazado MUST responder **429** con `code`
`invitation_cooldown` o `invitation_daily_limit`, el miembro `retry_after_seconds` y el header
`Retry-After` con el mismo valor. Dos reenvíos concurrentes MUST resultar en exactamente un envío.

#### Scenario: la función pura distingue los dos límites

- **GIVEN** el último envío hace 59 s, hace 60 s, y cinco envíos dentro de las últimas 24 h
- **WHEN** se calcula si se puede enviar
- **THEN** 59 s → `invitation_cooldown` con 1 s; 60 s → permitido; cinco en 24 h → `invitation_daily_limit` con los segundos hasta que venza el más viejo
- _Verificación pytest (unit):_ `test_retry_after_returns_cooldown_within_60_seconds`, `test_retry_after_allows_a_send_at_exactly_60_seconds`, `test_retry_after_returns_daily_limit_at_five_sends_in_24_hours` — a crear (mutantes obligatorios: `60`→`0`, `< 5`→`<= 5`)

#### Scenario: un envío de hace más de 24 h deja de contar

- **GIVEN** cinco envíos, el más viejo hace 24 h y 1 s
- **WHEN** se calcula si se puede enviar
- **THEN** está permitido, y el reclamo deja en la lista solo los envíos de las últimas 24 h más el nuevo
- _Verificación pytest (unit):_ `test_retry_after_forgets_sends_older_than_24_hours` — a crear (mutante obligatorio: `24 hours`→`24 minutes`)
- _Verificación pytest (integración, el SQL del reclamo):_ `test_resend_prunes_sends_older_than_24_hours_and_keeps_only_the_new_claim`, `test_resend_with_four_recent_sends_drops_the_one_outside_the_window` (mutantes: quitar el filtro de la poda; `24 hours`→`48 hours` y `>`→`>=` en el conteo y en la poda)

#### Scenario: el segundo reenvío en menos de un minuto es 429

- **GIVEN** un `pending` reenviado hace 10 s
- **WHEN** se reenvía otra vez
- **THEN** 429 `invitation_cooldown`, `retry_after_seconds` = 50 y header `Retry-After: 50`, sin envío
- _Verificación pytest (integración):_ `test_second_resend_within_60_seconds_returns_429_cooldown` — a crear
- _Verificación pytest (integración, bordes del SQL del reclamo):_ `test_resend_at_exactly_60_seconds_after_the_last_send_is_allowed`, `test_resend_at_59_seconds_after_the_last_send_returns_429_cooldown` (mutantes: `<=`→`<`, `60`→`59`/`61`)

#### Scenario: el sexto envío en 24 h es 429, contando el alta y los fallidos

- **GIVEN** un alta con el flag prendido cuyo envío falló, y cuatro reenvíos espaciados, dos de ellos fallidos
- **WHEN** se intenta un sexto envío dentro de las 24 h
- **THEN** 429 `invitation_daily_limit`, sin envío
- _Verificación pytest (integración):_ `test_sixth_send_within_24_hours_counting_the_signup_and_failures_returns_429` — a crear

#### Scenario: dos reenvíos concurrentes envían una sola vez

- **GIVEN** un `pending` sin envíos recientes y dos sesiones que reenvían a la vez
- **WHEN** ambas reclaman
- **THEN** una responde 200 y la otra 429, y el mailer registra un solo mensaje
- _Verificación pytest (integración, dos sesiones):_ `test_two_concurrent_resends_claim_exactly_once` — a crear

### Requirement: los-registros-de-invitacion-nunca-contienen-emails

Ningún registro de log emitido por el alta, el reenvío o el adapter MUST contener una dirección de
email ni su parte local. El éxito MUST registrarse con `user_id` y el `MessageId` de SES. Un fallo
MUST registrarse en WARNING con el código cerrado y el código de error de AWS, **sin** el texto ni la
traza de la excepción: el mensaje de SES incluye la dirección.

La auditoría MUST emitir, después del envío, exactamente una línea `invitation_sent` por
`mobeats_kb.audit` con `org_id`, `actor_id`, `target_id`, `via=post_users|resend`,
`outcome=sent|failed`, `error=<código>|none` y `message_id=<id>|none`, y nada más.

La verificación MUST leer el **logger raíz real** con la configuración de logging de la aplicación, no
un `caplog`, que instala su propio handler y deja pasar un cambio de nivel.

#### Scenario: alta, reenvío y fallo de SES no filtran el email

- **GIVEN** la configuración real de logging, leída con un handler en el logger raíz, y un fallo de SES cuyo mensaje contiene el email
- **WHEN** se da de alta un usuario, se reenvía su invitación y el envío falla
- **THEN** ningún registro contiene el email ni su parte local
- _Verificación pytest (unit):_ `test_invitation_logs_never_contain_the_email_on_the_real_root_logger` — a crear (mutante obligatorio: `str(exc)` en el log del adapter)

#### Scenario: un fallo que no se pudo registrar tampoco filtra el email

- **GIVEN** la configuración real de logging leída en el logger raíz, un fallo de SES y una base que rechaza el registro de ese fallo
- **WHEN** se da de alta un usuario y se reenvía su invitación
- **THEN** las respuestas no cambian (201 con `failed`; 200 con `failed`/`rejected`), cada intento emite una línea `invitation_failure_not_recorded` que nombra solo la clase de la excepción, y ningún registro contiene el email ni su parte local
- _Verificación pytest (unit):_ `test_unrecorded_invitation_failure_logs_never_contain_the_email` (`test_invitation_logging_pii.py`) — agregado por la mutación final (7.4)

#### Scenario: la línea de auditoría lleva solo ids y el resultado

- **GIVEN** la configuración real de logging leída en el logger raíz
- **WHEN** un reenvío termina en `sent`
- **THEN** hay exactamente una línea `invitation_sent` con `via=resend`, `outcome=sent`, `error=none` y el `message_id`, sin email
- _Verificación pytest (integración):_ `test_invitation_sent_audit_line_carries_ids_and_outcome_only` — a crear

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
`test_dev_tfvars_ships_the_ses_variables_empty`. Modificado por `encender-invitaciones-dev`, delta
`openspec/changes/archive/2026-10-27-encender-invitaciones-dev/specs/user-invitations/spec.md`.)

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
