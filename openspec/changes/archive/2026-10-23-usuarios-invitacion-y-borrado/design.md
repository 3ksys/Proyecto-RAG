# Design: usuarios-invitacion-y-borrado

> **Carril GRANDE.** Migración (`users`), ruta destructiva nueva, corte de sesiones, permiso IAM.
> **Base Alembic**: `b7c8d9e0f1a2` (`20261009_0001_…conversation_message_feedback`), verificada como
> head: ninguna migración la declara `down_revision`.
> **Tamaño**: excede las 800 palabras a propósito (precedente: `streaming-e-hilo-de-conversacion`):
> el carril exige ADR, impacto en identidad/RBAC y las tres preguntas del repo.
> Fuentes: `proposal.md` (con la ronda de preguntas resuelta), `explore.md`, Engram #3309.

## Enfoque técnico

Tres piezas independientes sobre la tabla `users`, todas detrás del permiso existente
`crear_editar_desactivar_usuarios`:

1. **Ciclo de vida**: `DELETE /users/{id}` (solo `pending`) y `PUT /users/{id}/deactivation`
   (desactivar/reactivar), con núcleos transaccionales sin commit (molde `apply_admin_role_change`),
   locks de fila y una excepción tipada con `code` cerrado.
2. **Invitación**: puerto `InvitationMailerPort` + adapter SES/null; mensaje como función pura;
   envío **síncrono best-effort después del commit**; reenvío con "reclamar y después enviar".
3. **Inercia**: flag apagado → `NullInvitationMailer`, statement IAM ausente, claves de chart vacías.

## Contradicciones con proposal/explore (verificadas)

| # | Dice | Evidencia | Resolución |
|---|---|---|---|
| C1 | Desactivar escribe `tokens_valid_from=now()` | `users.py:284` ("NUNCA `now()`"), `admin_role_audit.py:42-55` (piso = segundo siguiente, reloj de la app) | Se usa `revocation_floor()` |
| C2 | `invitation_send_count int` + "5 por 24 h" | Un contador sin ventana no expresa una ventana deslizante | `invitation_recent_sends timestamptz[]` (D4) |
| C3 | Errores vía `problem_for` existente | `error_handlers.py:196-205` enmascara el `detail` de todo `HTTPException` (422 → "HTTP Error") | Excepción dedicada + handler con `code` (precedente `AreaInUseError`, D3) |
| C4 | `failed`: "reenviarla desde la tabla" (explore Q9) | Reenviar vive en `EditUserModal`, no en la tabla | Copia: "desde el detalle del usuario" |
| C5 | — | `NewUserModal.onCreateUser` devuelve `Promise<void>` (`NewUserModal.tsx:116`) | Pasa a devolver el estado de la invitación (D9) |
| C6 | 429 con `Retry-After` leído por la UI | `ApiError` no expone headers (`lib/api/client.ts:75-95`), sí `problem` | La UI decide por `problem.code`; el header se envía igual |
| C7 | — | `DeactivateUserModal.tsx` existe, sin montar, y afirma un switch "Activo" que no existe | Se retira (D10); ningún spec vivo lo nombra (grep: solo archivo, ledger y comentarios) |
| C8 | — | La UI no tiene cómo saber si el flag está prendido | `ListUsersResponse.invitations_enabled` |

## Decisiones

### D1 — Datos (migración `c8d9e0f1a2b3`)

Archivo `versions/20261022_0001_c8d9e0f1a2b3_user_invitation_state.py`, `down_revision="b7c8d9e0f1a2"`,
DDL a mano, `SET LOCAL lock_timeout = '5s'` (mismo valor y razón que `b7c8d9e0f1a2`).

```sql
ALTER TABLE users
  ADD COLUMN invitation_last_sent_at timestamptz NULL,
  ADD COLUMN invitation_recent_sends timestamptz[] NOT NULL DEFAULT '{}'
    CONSTRAINT users_invitation_recent_sends_max_check CHECK (cardinality(invitation_recent_sends) <= 5),
  ADD COLUMN invitation_last_error text NULL
    CONSTRAINT users_invitation_last_error_check CHECK (invitation_last_error IN
      ('timeout','rejected','throttled','unavailable','unexpected'));
```

- Default constante → catálogo solamente (PG ≥ 11). Sin índice: toda lectura es por PK.
- **Grants**: `mobeats_app` tiene `SELECT, INSERT, UPDATE, DELETE` a nivel tabla sobre `users`
  (`20260603_0001:158`), cubre columnas nuevas y el `DELETE`. **Sin GRANT nuevo.** `mobeats_identity`
  tiene grants POR COLUMNA (`20260824_0002:314`, `20260901_0001:109`) y no recibe estas: test con
  `has_column_privilege`.
- `downgrade()`: `DROP COLUMN` ×3 (los CHECK caen con ellas). **Pérdida declarada**: historial de
  envíos. Reversibilidad verificada hasta `b7c8d9e0f1a2` explícito, nunca `-1`.
- `status` no cambia: `('pending','active','inactive')` ya existe (`20260824_0002:192-193`).

### D2 — Máquina de estados

| Desde | Acción | Hacia | Escritura |
|---|---|---|---|
| `pending` | primer login | `active` | `_ACTIVATE_PENDING_SQL` (sin cambios) |
| `pending` | Eliminar | (fila borrada) | `DELETE … WHERE id=:id AND status='pending'` |
| `pending` / `active` | Desactivar | `inactive` | `status='inactive', tokens_valid_from=:floor` |
| `inactive` | Reactivar | `pending` si `idp_subject IS NULL`, si no `active` | `status = CASE …`; `tokens_valid_from` intacto |

- **Reactivar un ex-`pending` vuelve a `pending`, y no es una preferencia**: `active` con
  `idp_subject NULL` viola `users_active_requires_idp_subject` (`20260824_0002:209-212`) → 500. Además
  es la verdad: nunca entró. Su primer login lo activa por el camino de siempre.
- **El piso persiste tras reactivar**: un token emitido antes de la desactivación sigue rechazado.
- **`inactive` bloquea el self-service — verificado, sin código nuevo**: `_resolve_existing` lanza
  `CODE_INACTIVE_ACCOUNT` (`identity_adapter.py:411-414`) y `resolve()` solo aprovisiona ante
  `CODE_UNKNOWN_USER` (`:386-395`). `resolve_by_user_id` rechaza `status <> 'active'` (`:608`) → 401 en
  el próximo request. Se fija con tests de integración (D11), no con una guarda nueva.
- **Borrar un `pending` con self-service ON no bloquea** (declarado; la confirmación lo dice).
- **Carreras**: `DELETE` toma `SELECT … FOR UPDATE` y borra con `WHERE status='pending'`. Si la
  activación gana, el `DELETE` ve `active` → 409. Si el `DELETE` gana, `_ACTIVATE_PENDING_SQL` afecta 0
  filas y el re-read da `None` → 401 "user disappeared" (`identity_adapter.py:1019-1020`). Desactivar
  un `pending` en carrera con su login: si gana la desactivación, el re-read ve `inactive` → 401
  (`:1025`); si gana el login, se desactiva un `active` — ambas válidas.

### D3 — Errores: una excepción con `code` cerrado

`application/services/user_management_errors.py` (stdlib):
`UserManagementError(code: UserManagementErrorCode, *, allowed_domains=(), retry_after_seconds=None)`.
Handler dedicado en `api/error_handlers.py` (registrado antes del catch-all), subclase de
`ProblemDetail` con miembros de extensión **ausentes, no null** (molde `DriveFolderAlreadyLinkedProblem`).

| `code` | HTTP | Extensión | Cuándo |
|---|---|---|---|
| `email_domain_not_allowed` | 422 | `allowed_domains` (ordenada) | alta o reenvío fuera de dominio |
| `self_action_forbidden` | 422 | — | objetivo = `claims.sub` (borrar/desactivar/reactivar) |
| `user_not_pending` | 409 | — | borrar o reenviar un no-`pending` |
| `user_referenced` | 409 | — | FK 23503 al borrar (defensivo: un `pending` no tiene datos) |
| `last_active_admin` | 409 | — | desactivar al último Admin activo |
| `invitations_disabled` | 409 | — | reenviar con el flag apagado |
| `invitation_cooldown` | 429 | `retry_after_seconds` + header `Retry-After` | < 60 s del último envío |
| `invitation_daily_limit` | 429 | ídem | 5 envíos en las últimas 24 h |

`detail` fijo en inglés, sin ids ni emails. Toda copia de usuario la arma el frontend por `code`.
404 sigue siendo `HTTPException(404)` (sin oráculo cross-tenant: RLS da el mismo 404).

### D4 — Throttle de reenvío: ventana deslizante exacta en la fila

| Opción | Tradeoff | Decisión |
|---|---|---|
| Contador + ventana fija | Simple; permite ~10 envíos en 1 h cruzando el borde | Rechazada |
| Tabla `user_invitation_sends` | Exacta; tabla nueva con RLS, grants y FK con cascade | Rechazada (superficie) |
| **Array de timestamps en `users`** | Exacta; sin tabla ni política nuevas; `CHECK ≤ 5` como respaldo | **Elegida** |

Reclamo (una sentencia, `:now` del reloj inyectable de la app, como `revocation_floor`):

```sql
UPDATE users u SET
  invitation_recent_sends = array_append(ARRAY(SELECT s FROM unnest(u.invitation_recent_sends) s
                              WHERE s > :now - interval '24 hours' ORDER BY s), :now),
  invitation_last_sent_at = :now, invitation_last_error = NULL
WHERE u.id = :id AND u.status = 'pending'
  AND (u.invitation_last_sent_at IS NULL OR u.invitation_last_sent_at <= :now - interval '60 seconds')
  AND (SELECT count(*) FROM unnest(u.invitation_recent_sends) s WHERE s > :now - interval '24 hours') < 5
RETURNING u.email, u.display_name
```

- **Los envíos fallidos CUENTAN** para los 60 s y los 5/24 h. Un timeout de lectura es ambiguo (SES
  pudo aceptar); devolver el cupo exige una segunda escritura que también puede fallar, y el límite es
  anti-abuso: tiene que valer cualquiera sea el resultado. Costo aceptado: una caída de SES consume
  hasta 5 intentos por día; la copia `failed` ofrece el link.
- Constantes y `retry_after(now, last_sent_at, recent_sends) -> (code, seconds)` como funciones puras
  en `application/services/invitation_throttle.py`.
- El alta **también reclama** (en el mismo `INSERT`, si el mailer está habilitado): cuenta como 1 de 5.
- El resultado se registra solo si falla: `UPDATE users SET invitation_last_error=:code WHERE id=:id
  AND invitation_last_sent_at=:claimed_at` — la guarda impide que un resultado viejo pise el de un
  reclamo posterior.

### D5 — Rutas

| Ruta | Cuerpo / respuesta | Notas |
|---|---|---|
| `DELETE /users/{user_id}` | — / 204 | Inventario `DESTRUCTIVE_ROUTE_INVENTORY`: `CAPABILITY`, `destroys_rows=True` |
| `PUT /users/{user_id}/deactivation` | `{"deactivated": StrictBool}`, `extra="forbid"` / `UserManagementItem` | Idempotente: ya en el estado → 200 sin escritura, sin piso, sin log |
| `POST /users/{user_id}/invitation` | — / 200 `ResendInvitationResponse` | No idempotente (envía) → POST |

| Opción para desactivar | Tradeoff | Decisión |
|---|---|---|
| `PATCH /users/{id}` con `status` | Rompe la garantía documentada de que el PATCH no nombra `status` (`users.py:222-229`) | Rechazada |
| Dos `POST …/deactivate` `…/reactivate` | Dos rutas, no-op sin semántica natural | Rechazada |
| `PUT …/status {"status":"active"}` | "active" miente: un ex-`pending` vuelve a `pending` | Rechazada |
| **`PUT …/deactivation {"deactivated": bool}`** | Molde exacto de `PUT …/admin {is_admin}` | **Elegida** |

- Todas: `user_id: uuid.UUID`, `require_org("crear_editar_desactivar_usuarios")`, GUC antes de todo SQL,
  y viven en `api/routers/users.py` (reusan `_LOCK_ACTIVE_ADMINS_SQL` y el molde sin exportar privados).
- **Orden de locks uniforme**: desactivar/reactivar toma `_LOCK_ACTIVE_ADMINS_SQL` y DESPUÉS el
  objetivo (`FOR UPDATE OF u`), igual que `apply_admin_role_change` → sin deadlock con `PUT …/admin`.
  `DELETE` y reenvío bloquean una sola fila.
- **Orden de verificaciones**: self (422) → existe (404) → estado (409) → guarda Admin (409).
- Núcleos sin commit: `apply_deactivation_change(conn, *, target_id, actor_id, deactivate)`,
  `delete_pending_user(conn, *, target_id, actor_id)`. El log va después del commit.
- **Auditoría** (`mobeats_kb.audit`, solo ids): `user_lifecycle_changed: org_id actor_id target_id
  action=deleted|deactivated|reactivated before_status after_status` y `invitation_sent: org_id
  actor_id target_id via=post_users|resend outcome=sent|failed error=<code>|none message_id=<id>|none`.
  Funciones en `application/services/user_lifecycle_audit.py` (molde `admin_role_audit.py`).

### D6 — Validación de dominio

Pura en `application/services/email_domain.py`: `allowed_email_domain(email, allowed) -> bool` y
`sorted_domains(allowed)`. Llamada en el **handler** (necesita `Settings` vía `Depends(get_settings)`),
antes de tocar la base. Reglas: tupla filtrada vacía → sin restricción (igual que el login,
`oidc_adapter.py:464`); dominio = lo que sigue al último `@`, comparado con `casefold()` en ambos
lados; **coincidencia exacta, sin subdominios** (el login exige `hd in tuple`, `:475`). Sin `@` y con
restricción → rechazo. También en el reenvío (D7): la regla existe para no invitar a quien no puede
entrar; no toca filas existentes (decisión 4 del usuario).

### D7 — Envío

```python
# ports/invitation_mailer_port.py
class InvitationErrorCode(StrEnum): TIMEOUT, REJECTED, THROTTLED, UNAVAILABLE, UNEXPECTED
@dataclass(frozen=True) class InvitationMessage: to: str; subject: str; text: str; html: str
@dataclass(frozen=True) class SendOutcome: status: Literal["sent","failed"]; message_id: str | None; error: InvitationErrorCode | None
class InvitationMailerPort(ABC):
    enabled: bool                                              # property
    async def send(self, message: InvitationMessage) -> SendOutcome  # NUNCA lanza
```

- **Mensaje** (`application/services/invitation_message.py`, pura):
  `build_invitation_message(*, to, recipient_name, inviter_name, app_url) -> InvitationMessage` con el
  texto de #3309. Fallbacks: destinatario vacío → "Hola,"; remitente vacío → "Un administrador". HTML
  mínimo sin imágenes remotas; **todo valor interpolado en HTML pasa por `html.escape(..., quote=True)`**
  (nombres y el `href`). `app_url = settings.frontend_origin`.
- **SES** (`infrastructure/adapters/email/ses_invitation_mailer.py`): un `aioboto3.Session` por
  proceso, cliente `sesv2` por llamada (`async with`, molde `s3_adapter.py:88,123`);
  `botocore.config.Config(connect_timeout=2, read_timeout=4, retries={"max_attempts": 2, "mode":
  "standard"})` **y** `asyncio.timeout(8)` como techo total. `send_email(FromEmailAddress=formataddr(
  (sender_name, sender), charset="utf-8"), Destination={"ToAddresses":[to]}, Content.Simple` con
  `Charset="UTF-8"`, `ConfigurationSetName` solo si no está vacío). Mapeo: timeouts → `timeout`;
  `EndpointConnectionError` → `unavailable`; `ClientError` `MessageRejected`,
  `MailFromDomainNotVerifiedException`, `AccountSuspendedException`, `SendingPausedException`,
  `NotFoundException` → `rejected`; `TooManyRequestsException`, `LimitExceededException` → `throttled`;
  resto → `unexpected`. Log (`mobeats_kb.invitations`, WARNING, **sin `exc_info` ni `str(exc)`**: el
  mensaje de SES incluye la dirección) con solo `error` y el código AWS. Éxito: INFO con `MessageId`.
- `NullInvitationMailer` (`enabled=False`): los llamadores no invocan `send` si `enabled` es falso;
  si igual se llamara (bug de composición), devuelve `failed/unexpected` y loguea ERROR, sin lanzar —
  el contrato del puerto se mantiene. `FakeInvitationMailer` en `tests/support/invitation_doubles.py`
  (molde `drive_sync_doubles.py`), con resultado programable y registro de mensajes.
- **Composición**: `get_invitation_mailer()` `lru_cache` en `api/dependencies/__init__.py`, elige por
  `settings.invitation_email_enabled`. Tests: `dependency_overrides`.
- **`POST /users`**: dominio → (txn: coherencia, duplicado, nombre del actor, `INSERT` con reclamo si
  `enabled`) → commit → log de rol (existente) → si `enabled`: `send` → si `failed`, registrar en txn
  corta (un error de base ahí se loguea y no cambia el 201) → audit → **201 siempre** con
  `invitation.status ∈ {sent, failed, disabled}`. Orquestación compartida con el reenvío en
  `api/user_invitations.py` (composition root).
- **Reenvío**: `enabled` (409) → txn: `SELECT … FOR UPDATE` (404/409) → dominio (422) → reclamo D4 (0
  filas → 429 con `retry_after` calculado sobre la fila bloqueada) → commit → envío → registro → 200.
- **Settings** (`api/settings.py`): `invitation_email_enabled: bool = False`, `invitation_sender: str =
  ""`, `invitation_sender_name: str = ""`, `ses_region: str = ""`, `ses_configuration_set: str = ""`.
  Validador `_require_coherent_invitation_email` (molde `:1130`): con el flag prendido exige remitente
  con `@`, `ses_region` no vacía y `frontend_origin` `https://` (si no, el mail llevaría `localhost`).

### D8 — Infra

- `modules/iam/variables.tf`: `ses_identity_arn`, `ses_configuration_set_arn`, `ses_from_address`
  (string, default `""`). `main.tf`, en `data.aws_iam_policy_document.backend`: `dynamic "statement"`
  con `for_each = var.ses_identity_arn == "" ? [] : [1]`, `sid="SesSendInvitation"`,
  `actions=["ses:SendEmail"]`, `resources=compact([identity, configuration_set])`, condición
  `StringEquals ses:FromAddress = [var.ses_from_address]`. `lifecycle.precondition` en
  `aws_iam_role_policy.backend`: identidad vacía o remitente no vacío. Output `ses_send_enabled`.
- Root `main.tf`/`variables.tf` pasan las tres; `envs/dev.tfvars` con `""` y comentario del runbook.
- Chart: `templates/configmaps.yaml` agrega `INVITATION_EMAIL_ENABLED`, `INVITATION_SENDER`,
  `INVITATION_SENDER_NAME`, `SES_REGION`, `SES_CONFIGURATION_SET` desde `appConfig.*`
  (`invitationEmailEnabled: false`, resto `""`) en `values.yaml` y `values-dev.yaml`. Sin secretos
  (IRSA).

### D9 — Frontend

- **Tipos** (`types/api.ts`): `InvitationState {last_sent_at, sends_last_24h, last_error}`;
  `UserManagementRow.invitation: InvitationState | null` (null salvo `pending`);
  `ListUsersResponse.invitations_enabled`; `CreateUserResponse.invitation.status`.
- **Hooks** (`lib/api/`): `useDeleteUser`, `useSetUserDeactivation`, `useResendInvitation`. Su
  `onSuccess` SOLO invalida `["users"]`; nada de `setState`/toast a nivel hook.
- **`lib/users/userActionErrors.ts`** (pura): `code` → copia en voseo; dominio:
  "Solo se pueden dar de alta mails de {a} o {b}." desde `allowed_domains`.
- **`NewUserModal`**: `onCreateUser: (input) => Promise<InvitationSendStatus | void>` (`void` →
  `disabled`). `disabled` → copia actual intacta; `sent` → "Usuario creado. Le enviamos una invitación a
  {email}."; `failed` → "Usuario creado, pero no pudimos enviar la invitación. Podés reenviarla desde el
  detalle del usuario o pasarle este link: {url}". "Copiar link", "Listo" y `attemptRef` en los tres.
  El 422 de dominio se muestra en el formulario.
- **`EditUserModal`**: sección "Invitación" (solo `pending` y `invitations_enabled`): "Reenviar
  invitación" sin confirmación, resultado inline. Sección "Acceso": `pending` → "Eliminar usuario" y
  "Desactivar usuario"; `active` → "Desactivar usuario" (oculto si `isSelf`, con nota); `inactive` →
  "Reactivar usuario". `view` pasa a `"form" | {confirm: "role"|"delete"|"deactivate"|"reactivate"}` en
  el mismo `FormModalShell`. Copias: Eliminar agrega literal "Si esta persona tiene cuenta de Google de
  Tekiio, igual va a poder ingresar."; Desactivar reusa "Al desactivar al usuario {email} éste perderá
  el acceso a la plataforma de forma inmediata." + "Sus datos se conservan. Podés reactivarlo cuando
  quieras.". `mountedRef` se reemplaza por **`attemptRef`** (avanza al abrir, cerrar y desmontar) en
  TODOS los handlers.
- **`UserTableRow`**: bajo `UserStatusPill`, si `pending`: `last_error` → "Invitación no enviada";
  `last_sent_at` → "Invitación enviada el {dd/mm}".
- 429 → copia por `code` (`invitation_cooldown`: "Ya enviamos una invitación hace menos de un minuto.";
  `invitation_daily_limit`: "Ya se enviaron 5 invitaciones en las últimas 24 horas."), sin leer headers.

### D10 — `DeactivateUserModal` se retira

Montarlo daría un diálogo anidado y duplicaría la confirmación interna que ya usa el cambio de tipo.
Se borran el componente y su test; se actualizan los comentarios de `types/users.ts`,
`app/(app)/users/page.tsx` y `ShareConversationModal.tsx`. Su frase de Figma D.6 sobrevive en D9.

### D11 — Testing

| Capa | Qué | Cómo |
|---|---|---|
| Unit | dominio, throttle, mensaje (escape con `<script>`), fallbacks, validador | Funciones puras, parametrizadas |
| Unit | SES adapter: kwargs exactos, `ConfigurationSetName` ausente, mapeo de errores, techo de 8 s | Fábrica de cliente stub (async CM) |
| Unit | handler de `UserManagementError`: forma exacta, extensiones ausentes | `test_rfc7807_handlers.py` |
| Unit | inventario DELETE | `DESTRUCTIVE_ROUTE_INVENTORY` + `conversation-endpoints` :1109 |
| Unit | **PII**: alta, reenvío y fallo de SES cuyo mensaje contiene el email | Handler en el **logger raíz real**, no `caplog`; ningún registro contiene email ni local-part |
| Integración | migración up/down a `b7c8d9e0f1a2`, CHECKs, `mobeats_identity` sin privilegio en las 3 columnas | testcontainers |
| Integración | carreras: borrar vs activar (dos órdenes), dos reenvíos concurrentes (gana uno), dos desactivaciones de los dos últimos Admins por un no-Admin con permiso (una 409) | Dos sesiones, T1 retiene locks (molde `test_users_admin_role.py`) |
| Integración | desactivado → 401 por id; login por email con self-service ON → `inactive`, sin fila nueva; reactivar ex-`pending` → `pending`; token previo sigue 401 tras reactivar | Adapter real |
| Frontend | modales por estado, confirmaciones, resolución tardía tras cerrar, botón oculto con flag apagado, copias por `code` | vitest + guards transversales |

**Mutantes obligatorios** (guards/frontera): `casefold` quitado; `==` → `endswith` en dominio; tupla
vacía → rechazo; `AND status='pending'` del `DELETE` quitado; `FOR UPDATE` del `DELETE` quitado;
chequeo self quitado; `if not others` → `if False`; `tokens_valid_from=:floor` quitado; `CASE` de
reactivación → siempre `'active'`; `60` → `0`; `< 5` → `<= 5`; `24 hours` → `24 minutes`;
`status='pending'` del reclamo quitado; guarda `invitation_last_sent_at=:claimed_at` quitada; catch-all
del adapter quitado (debe dar 201 `failed`, no 500); `str(exc)` en el log del adapter; `html.escape`
quitado; selección del mailer invertida; frontend: chequeo de `attemptRef` quitado; ocultamiento de
"Reenviar" con flag apagado quitado.

## Flujo

```
POST /users ─ dominio ─┐
                       ├─ txn: coherencia · duplicado · INSERT(+reclamo) ─ COMMIT
                       └─ enabled? ─ send() ─ failed? ─ UPDATE last_error (guardado) ─ audit ─ 201
POST /users/{id}/invitation ─ enabled? ─ txn: FOR UPDATE · dominio · reclamo ─ COMMIT ─ send ─ 200|429
PUT .../deactivation ─ self? ─ txn: lock Admins → lock objetivo · guarda · UPDATE(+piso) ─ COMMIT ─ audit
DELETE /users/{id} ─ self? ─ txn: FOR UPDATE · ¿pending? · DELETE WHERE pending ─ COMMIT ─ audit ─ 204
```

## Archivos

| Archivo | Acción |
|---|---|
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20261022_0001_c8d9e0f1a2b3_user_invitation_state.py` | Crear |
| `apps/backend/src/mobeats_kb/api/routers/users.py` | Modificar: GET/POST + 3 rutas + núcleos |
| `apps/backend/src/mobeats_kb/api/schemas/users.py` | Modificar: `invitation`, `invitations_enabled`, `DeactivationRequest`, `ResendInvitationResponse` |
| `apps/backend/src/mobeats_kb/api/user_invitations.py` | Crear: orquestación reclamo/envío/registro |
| `apps/backend/src/mobeats_kb/api/error_handlers.py` | Modificar: handler `UserManagementError` |
| `apps/backend/src/mobeats_kb/api/settings.py` | Modificar: 5 settings + validador |
| `apps/backend/src/mobeats_kb/api/dependencies/__init__.py` | Modificar: `get_invitation_mailer` |
| `apps/backend/src/mobeats_kb/ports/invitation_mailer_port.py` | Crear |
| `apps/backend/src/mobeats_kb/application/services/{email_domain,invitation_message,invitation_throttle,user_management_errors,user_lifecycle_audit}.py` | Crear |
| `apps/backend/src/mobeats_kb/infrastructure/adapters/email/{__init__,ses_invitation_mailer,null_invitation_mailer}.py` | Crear |
| `apps/backend/tests/unit/test_destructive_route_authorization.py` | Modificar: inventario |
| `apps/backend/tests/support/invitation_doubles.py` | Crear: `FakeInvitationMailer` |
| `infra/terraform/modules/iam/{main,variables,outputs}.tf`, `infra/terraform/{main,variables}.tf`, `envs/dev.tfvars` | Modificar |
| `charts/mobeats-kb/templates/configmaps.yaml`, `values.yaml`, `values-dev.yaml` | Modificar |
| `apps/frontend/types/api.ts`, `lib/api/use{DeleteUser,SetUserDeactivation,ResendInvitation}.ts`, `lib/users/userActionErrors.ts` | Modificar/Crear |
| `apps/frontend/components/organisms/{NewUserModal,EditUserModal}.tsx`, `components/molecules/UserTableRow.tsx`, `app/(app)/users/page.tsx` | Modificar |
| `apps/frontend/components/organisms/DeactivateUserModal.tsx` + test | Borrar |
| `docs/planning/pendientes.md` | Modificar: P-11 |

## Lotes de apply

| Lote | Unidades | Gate |
|---|---|---|
| 1 Backend ciclo de vida | migración+test · `UserManagementError`+handler · dominio en `POST` · settings+validador · `GET` con `invitation`/`invitations_enabled` · `DELETE`+inventario · `PUT …/deactivation`+guardas · auditoría · tests de identidad (D2) | ruff, format, mypy, import-linter; dirigidos unit+integración (Docker arriba) |
| 2 Backend invitación | puerto · mensaje · throttle · SES/null/fake · composición · envío en `POST` · reenvío · test PII raíz | ídem + mutantes de D11 del backend |
| 3 Infra | módulo IAM · root+tfvars · chart+values · `pendientes.md` | `terraform fmt -check`, `validate`, `helm lint/template` |
| 4 Frontend | tipos · 3 hooks · errores · `NewUserModal` · `EditUserModal` · `UserTableRow`+page · retiro D10 | tsc, eslint, vitest dirigido + guards transversales; mutantes frontend |

Orden: 1 → 2 → 4; 3 es independiente (candidato a `9_parallel_writers` en worktree; ~4 unidades, en
el piso). Suite completa una vez en gates.

## Las tres preguntas del repo

1. **¿Qué pierde el usuario?** El admin ya no puede crear emails fuera de `google_workspace_hds`, y
   tampoco reenviar a `pending` viejos fuera de dominio. Un email de dominio **secundario/alias** del
   Workspace (cuyo `hd` es el primario) queda rechazado si no está en la tupla. Un desactivado conserva
   sus datos, invisibles. Con el flag apagado no pierde nada: copia y flujo actuales intactos.
2. **¿Async tras desmontar/cerrar?** Toda acción de `EditUserModal` y la creación descartan el
   resultado de un intento viejo (`attemptRef`); los hooks solo invalidan caché, lo que es seguro sin
   componente.
3. **¿Controles hacia una URL congelada?** Ninguno: todo es modal sobre `/users`, sin navegación ni
   `GET` por id. Tras eliminar, el modal se cierra y `editingUser` vuelve a `null`.

## Threat Matrix

N/A — sin shell, subprocesos, automatización de VCS/PR ni clasificación de ejecutables. Las rutas HTTP
nuevas se cubren con el inventario destructivo, RBAC y 4R.

## Riesgos aceptados

- **Borrar y volver a crear un `pending` reinicia el cupo de reenvíos (review 4R, RISK-002; aceptado
  por el usuario el 2026-10-23).** El límite de 5 envíos por 24 h vive en la fila (D4): `DELETE
  /users/{id}` la borra y un `POST /users` con el mismo email crea otra con la lista vacía, así que
  esa dirección puede recibir más de 5 invitaciones en 24 h. Se acepta sin código porque: (1) las
  dos rutas exigen `crear_editar_desactivar_usuarios`, o sea, un Admin; (2) queda auditado por id: el
  borrado en `user_lifecycle_changed` (`action=deleted`) y cada envío —también el del alta— en
  `invitation_sent` (`via=post_users` o `resend`), con `actor_id` y `target_id`, así que el abuso
  es atribuible (el alta de un Miembro no tiene línea propia —la de un Admin sí, `admin_role_changed`
  con `via=post_users`—, pero sin envío no hay abuso que atribuir); (3) mitigarlo exigiría un historial de envíos **por dirección** que sobreviva al
  borrado de la fila, y eso es guardar emails fuera de `users`, justo lo que D4 y la regla de logs
  sin emails evitan.

## Migración / Rollout

Se embarca inerte. Rollback: flag `false` → `NullInvitationMailer`; variables SES vacías → `terraform
apply` quita el statement; `alembic downgrade b7c8d9e0f1a2` (pierde historial de envíos). Runbook de
habilitación: proposal §Dependencies (más `ses_from_address`).

## Open Questions

- [x] Ninguna bloqueante. Las dos vetables quedaron **aceptadas por el usuario el 2026-10-22**: la
  regla de dominio también aplica al reenvío (D6), y los envíos fallidos (incluido el inicial del alta)
  cuentan para el cupo de 5 por 24 h (D4).
