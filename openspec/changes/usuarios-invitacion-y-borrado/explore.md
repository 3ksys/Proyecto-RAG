# Exploración: usuarios-invitacion-y-borrado (carril Grande)

Origen: U-02b (UAT-54779, envío real de la invitación y reenvío para `pending`) y P-11 (borrado de
usuarios), agrupados en un ciclo por decisión del usuario (2026-10-22). Fuera de alcance: P-01, P-02.

## Contradicciones con el brief (verificadas)

1. **No existe ninguna vía de API para desactivar.** `PATCH /users/{id}` solo escribe
   `level_id`/`subarea_id` (`api/routers/users.py:230-232`); ningún archivo de `api/` hace `SET status`.
   El estado `inactive` existe en el schema (`20260824_0002...:192-193`) y el resolver lo rechaza
   (identity-provisioning spec:45-47, :277), pero solo se alcanza por SQL a mano.
2. **El auto-aprovisionamiento self-service está ENCENDIDO en dev** (`charts/mobeats-kb/values-dev.yaml:192`
   `selfServiceOrgId`, con `googleWorkspaceHd: "tekiio.com.ar,tekiio.com"` en :150). Un borrado físico de
   un usuario de esos dominios **no le quita el acceso**: en el próximo login vuelve a aparecer. Solo una
   fila `inactive` lo bloquea.
3. **Solo hay UNA FK viva a `users`**: `conversations.shared_by_user_id` (`20260824_0004...:106-107`), sin
   `ON DELETE`. `role_grants` y `project_roles` fueron dropeadas. Las columnas de dueño
   (`conversations.owner_user_id`, `conversation_messages.owner_user_id`, `personal_projects.owner_user_id`,
   tabla de scope de `20261002_0001:223`) son `text` SIN FK (deuda R13, `20260824_0001...:31`) y su RLS
   filtra por `owner_user_id = app.current_user_id`: el admin no puede ver ni borrar datos de otro usuario
   con `mobeats_app`.
4. **El frontend dev está detrás de un filtro por IP** (`values-dev.yaml:332`,
   `alb.ingress.kubernetes.io/inbound-cidrs`): un invitado fuera de los CIDR permitidos no llega con el link.
5. `POST /users` no valida el dominio del email (`api/schemas/users.py:206-209`): se puede crear (e invitar)
   un email que nunca va a poder entrar, porque el adapter OIDC exige `hd` del Workspace.
6. No hay página de detalle de usuario: el detalle es `EditUserModal` (`components/organisms/EditUserModal.tsx`),
   abierto desde la flecha de la fila (`components/molecules/UserTableRow.tsx:115-136`).

## Q1 — SES: cuenta, región, permisos

- Cuenta del cluster: **828876761290** (`values-dev.yaml:26`), región `us-east-1`
  (`infra/terraform/envs/dev.tfvars:10`, `backend.tf:12`).
- ¿Es "la cuenta de Tekiio"? Muy probable, no probado: state en `tekiio-terraform-state`
  (`infra/terraform/README.md:51`), VPC del stack de Tekiio consumida read-only, hosted zone
  `tekiio.mobeats.io` en esta cuenta (`dev.tfvars:27`). Confirmar el account id con el dueño.
- Rol: `aws_iam_role.backend` (`infra/terraform/modules/iam/main.tf:59-99`), compartido por api y worker.
- Red: sin NetworkPolicy; egress por NAT (`modules/security/main.tf:20-23`). SES alcanzable sin cambios.
- SDK: `aioboto3` ya es dependencia (`apps/backend/pyproject.toml:14`), confinado a `infrastructure` por
  import-linter (`pyproject.toml:258-259`). Cliente `sesv2`, `send_email` con `Content.Simple`.

**Recomendación**: extender el rol IRSA existente con un statement `SesSendInvitation` (`ses:SendEmail`
sobre la identidad y, si existe, el configuration set), con condición `ses:FromAddress` = remitente fijo.
Variables nuevas del módulo `iam` (`ses_identity_arn`, `ses_configuration_set_arn`), vacías = sin
statement. Rol cross-account solo si SES vive en otra cuenta.

### Checklist para el dueño de la cuenta AWS de Tekiio

1. Account id donde está SES habilitado (¿es 828876761290?).
2. Región de SES (identidades y sandbox son por región).
3. Identidad verificada (dominio o dirección), remitente exacto y display name.
4. Estado de DKIM, SPF (MAIL FROM) y DMARC del dominio remitente.
5. ¿Cuenta en sandbox? Si sí, solo se envía a direcciones verificadas.
6. Cuota de envío (por segundo / por 24 h).
7. Configuration set existente y si publica bounce/complaint/delivery (SNS/EventBridge).
8. Permiso para que Terraform de este stack agregue el statement al rol `mobeats-kb-dev-backend-irsa`.
9. ¿Alguna SCP de la organización que restrinja SES?

## Q2 — Forma port/adapter (hexagonal)

- Puertos en `ports/*_port.py` (ABC, ver `queue_port.py`); adapters en `infrastructure/adapters/<tema>/`;
  composición en `api/dependencies/__init__.py` (p. ej. Bedrock `:507-523`).
- Propuesta: `ports/invitation_mailer_port.py` (`send_invitation(*, to, display_name, app_url,
  inviter_name) -> SendOutcome`), `infrastructure/adapters/email/ses_invitation_mailer.py`,
  `NullInvitationMailer` (inerte, devuelve `disabled`), fake en tests. Mensaje como función pura en
  `application/services/invitation_message.py`.
- Settings: `invitation_email_enabled: bool = False`, `ses_region`, `invitation_sender`,
  `invitation_sender_name`, `ses_configuration_set`; validador que rechaza en boot `enabled=True` con
  remitente o región vacíos (patrón `_require_coherent_self_service_provisioning:1130`). Link:
  reutilizar `frontend_origin` (`settings.py:483`).
- Chart: claves nuevas en `templates/configmaps.yaml`, vacías por defecto.
- Inerte: con el flag apagado se inyecta `NullInvitationMailer`; `POST /users` responde como hoy más
  `invitation.status="disabled"`.

## Q3 — Envío síncrono vs arq

- Precedente: efectos secundarios encolados después del commit (`api/routers/sources.py:26`, `:243`).
- Pero el worker tiene `max_jobs=1` y `job_timeout=1800` (`worker_settings.py:640-644`): una invitación
  quedaría detrás de una ingesta de hasta 30 min.
- **Recomendación: síncrono, best-effort, después del commit**, con timeouts cortos (connect/read 3-5 s,
  `max_attempts=2`). Cualquier excepción se captura, se persiste como código en `invitation_last_error`, y
  `POST /users` responde 201 igual con `invitation.status="failed"`. "Reenviar invitación" es el reintento.

## Q4 — Estado a persistir (migración)

- Columnas nuevas en `users`: `invitation_last_sent_at timestamptz NULL`,
  `invitation_send_count int NOT NULL DEFAULT 0`, `invitation_last_error text NULL` (códigos cortos).
- Grants: `mobeats_app` tiene grants a nivel tabla sobre `users` (`20260603_0001...:158`) → sin GRANT nuevo.
  `mobeats_identity` tiene grants por columna y NO debe recibir estas columnas.
- Reenvío idempotente y limitado con UPDATE condicional ("reclamar y después enviar"):
  `WHERE id=:id AND status='pending' AND (invitation_last_sent_at IS NULL OR invitation_last_sent_at <
  now() - interval '60 seconds')`. 0 filas → 404 / 409 (no pending) / 429 (`Retry-After`). Tope sugerido:
  60 s entre envíos y 5 por 24 h.
- `UserManagementItem` gana `invitation: {last_sent_at, send_count, last_error} | null`.

## Q5 — Contenido del mail

- Único requisito: UC-R1 "Post-condición: se envía email con link de activación"
  (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:208`). Es la única mención a
  mail/invitación en `docs/requirements/`.
- La activación ocurre en el primer login con Google: el link es la URL de la app (`frontend_origin`). Sin
  token de invitación firmado (sería superficie de auth nueva).
- Propuesta (voseo): asunto "Te invitaron a Mobeats KB"; cuerpo: "Hola {nombre}, {admin} te dio acceso a
  Mobeats KB. Ingresá con tu cuenta de Google de {dominio} en {link}." Texto plano + HTML mínimo.

## Q6 — Borrado (P-11)

| Tabla/columna | Tipo | Efecto de un DELETE físico |
|---|---|---|
| `conversations.shared_by_user_id` | FK sin ON DELETE | falla 23503 si el usuario compartió alguna conversación |
| `conversations.owner_user_id` / `conversation_messages.owner_user_id` | text sin FK | huérfanas e invisibles para siempre (RLS por dueño) |
| `personal_projects.owner_user_id` | text sin FK | huérfanos invisibles |
| `level_area_access.granted_by` | uuid sin FK | queda colgando (solo procedencia) |
| logs `mobeats_kb.audit` | ids en log | inmutables, ok |

Sesiones: `resolve_by_user_id` rechaza sin fila o con `status<>'active'` (identity-provisioning
spec:489-491) → 401 en el próximo request; además se puede subir `tokens_valid_from`.

| Opción | Pros | Contras |
|---|---|---|
| A. DELETE físico siempre | simple; libera el email | rompe por FK; datos huérfanos; con self-service ON se re-aprovisiona |
| B. Soft delete (`status='deleted'` + anonimizar) | integridad | estado nuevo en CHECK, resolver, listados y unicidad |
| **C. Híbrido (recomendado)** | `DELETE` físico SOLO de `pending` (nunca entró: sin datos); para `active`, **Desactivar** (`status='inactive'` + `tokens_valid_from=now()`), reversible con **Reactivar** | un activo no desaparece de la tabla; no es "derecho al olvido" |

Reglas (C): no borrarse/desactivarse a sí mismo (422); no desactivar al último Admin activo (409,
reutilizar `_LOCK_ACTIVE_ADMINS_SQL`, `users.py:253-255`); `DELETE ... WHERE id=:id AND status='pending'`
con lock de fila para evitar la carrera con una activación concurrente (0 filas → 409). Auditoría en
`mobeats_kb.audit` con ids, nunca email.

## Q7 — Permisos

- `GET/POST /users` → `require_org("crear_editar_desactivar_usuarios")` (`users.py:473,532`).
- Reenviar, borrar pending, desactivar/reactivar → el mismo permiso. Sin permiso nuevo.
- `tests/unit/test_destructive_route_authorization.py:134` mantiene un inventario CERRADO de rutas
  DELETE: `DELETE /users/{user_id}` debe agregarse con su `Containment`.

## Q8 — Specs a tocar

- `api-endpoints`: `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` (:941),
  `get-users-gestion-de-org-admin` (:882); nuevos: reenviar, `DELETE /users/{id}`, desactivar/reactivar.
- `identity-provisioning`: :277 (desactivar pasa a tener endpoint); escenario de usuario borrado;
  interacción con self-service.
- `frontend-app-shell`: `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia` (:1428-1490) **se vuelve
  falso** con el envío habilitado → MODIFIED: la copia depende de `invitation.status`
  (`sent`/`failed`/`disabled`). Posibles toques en la tabla (:1273) y en `EditUserModal` (:991).
- `docs/planning/pendientes.md`: corregir "PATCH (desactivar)" de P-11.
- Capability nueva sugerida: `user-invitations`, o incluirlo en `identity-provisioning`.

## Q9 — Frontend

- Acciones en `EditUserModal`: sección "Invitación" (solo pending: "Reenviar invitación", "Enviada hace X")
  y zona de peligro: "Eliminar usuario" (pending) / "Desactivar usuario" / "Reactivar usuario", con la
  confirmación interna de `EditUserModal` (`:37-49`), no `DeleteConfirmDialog` (su copia es de fuentes).
- Tabla: estado de invitación como texto secundario bajo `UserStatusPill` para pending.
- `NewUserModal` éxito: `sent` → "Usuario creado. Le enviamos una invitación a {email}."; `failed` →
  "Usuario creado, pero no pudimos enviar la invitación. Podés reenviarla desde la tabla o pasarle este
  link: {link}"; `disabled` → copia actual. Hooks `useResendInvitation`, `useDeleteUser`,
  `useSetUserStatus`. Cuidar resoluciones tardías tras cerrar (precedente RELIABILITY-001).

## Alcance

- IN: puerto + adapter SES + null/fake; settings + chart + statement IAM; migración de columnas de
  invitación; envío en `POST /users`; reenviar (throttled); `DELETE` (solo pending); desactivar/reactivar;
  auditoría; UI; deltas de spec.
- OUT: P-01, P-02; eventos de bounce/complaint por SNS; borrado/anonimización de datos de usuarios
  activos; tokens de invitación firmados; plantillas i18n; filtro IP del frontend.

## Riesgos

- Bloqueante externo: datos de SES. El feature se diseña para embarcarse inerte (flag apagado).
- Enumeración de emails: endpoints solo para admin con permiso; no exponer el resultado crudo de SES.
- Abuso de reenvío: destinatario = email de la fila, nunca del body; throttle por fila.
- PII en logs: loguear `user_id` y `MessageId`, nunca email ni cuerpo.
- Deliverability y filtro IP de dev pueden hacer que "funciona" no se vea en UAT.
- Emails fuera del dominio Workspace: el invitado no podrá entrar.
- Carrera activación vs borrado de pending: lock de fila + `WHERE status='pending'`.

## Preguntas de producto abiertas

No las responde `docs/requirements/` (revisados casos-de-uso-areas-proyectos-roles, PRD,
modelo-roles-permisos y la matriz):

1. ¿"Eliminar" un usuario ACTIVO debe borrar sus datos o alcanza con desactivarlo? (Recomendación: desactivar.)
2. Remitente, display name y nombre del producto en el mail.
3. ¿Bloquear o advertir el alta de emails fuera de `tekiio.com` / `tekiio.com.ar`?
