# Proposal: usuarios-invitacion-y-borrado

> Carril **Grande**: migración (`users`), permisos y ruta destructiva nueva (`DELETE /users/{id}`),
> corte de sesiones (`status`/`tokens_valid_from`) y un permiso IAM nuevo. Agrupa U-02b y P-11
> (UAT-54779) en un solo ciclo. Ciclo completo + **4R**.
> Exploración: `explore.md` de este cambio. Decisiones de producto: Engram #3309 (2026-10-22), no se
> reabren.
>
> **Trazabilidad al PRD**: UC-R1, "Post-condición: se envía email con link de activación"
> (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:208`). Es la única mención a
> mail en `docs/requirements/`. El borrado (P-11) no tiene sección en el PRD: requerimiento del UAT.

## Intent

1. **El alta no avisa.** `POST /users` crea la fila `pending` y nada más; el admin tiene que avisar a
   mano (la copia actual lo admite: `frontend-app-shell §el-alta-de-usuario-no-promete-un-mail-que-no-se-envia`).
2. **No hay forma de sacar a nadie.** Ninguna ruta escribe `status` (`api/routers/users.py:230-232`);
   `inactive` solo se alcanza por SQL. Con self-service ON en dev, un borrado físico tampoco revoca:
   el próximo login re-aprovisiona.
3. **Se pueden dar de alta emails que nunca van a poder entrar** (sin validación de dominio; el login
   exige `hd`).

## Scope

### In Scope

- **Validación de dominio en `POST /users`**: rechazo si el dominio del email no está en
  `google_workspace_hds`; mensaje derivado de esa tupla (ordenada), no hardcodeado. Tupla vacía (Keycloak
  local) → sin restricción, igual que el login.
- **Ciclo de vida**: `DELETE /users/{id}` solo `pending` (borrado físico, lock de fila,
  `WHERE status='pending'`, 0 filas → 409); **Desactivar** (`status='inactive'` + `tokens_valid_from=now()`)
  de un `active` **o de un `pending`** (decisión del usuario 2026-10-22: borrar un `pending` con
  self-service ON no lo bloquea; desactivar sí) y **Reactivar** de un `inactive`. Sin auto-borrado/auto-desactivación (422); no desactivar al
  último Admin activo (409, lock existente). Mismo permiso `crear_editar_desactivar_usuarios`.
- **Invitación**: `InvitationMailerPort` + adapter SES (`sesv2`) + `NullInvitationMailer`; mensaje como
  función pura con el texto de #3309; envío **síncrono best-effort después del commit**, timeouts
  cortos; `POST /users` responde 201 siempre con `invitation.status` `sent|failed|disabled`.
- **Reenviar** (solo `pending`): UPDATE condicional "reclamar y después enviar", 60 s entre envíos,
  máx. 5/24 h → 429 con `Retry-After`; destinatario siempre el email de la fila.
- **Migración**: `invitation_last_sent_at`, `invitation_send_count`, `invitation_last_error` (código) en
  `users`; sin grants a `mobeats_identity`. `GET /users` expone `invitation`.
- **Flag** `invitation_email_enabled=False` + validador de boot; claves de chart vacías; statement IAM
  `ses:SendEmail` condicionado a `ses:FromAddress`, ausente con variables vacías. **Se embarca inerte.**
- **Auditoría** en `mobeats_kb.audit` con ids, nunca emails.
- **Frontend**: `NewUserModal` por `invitation.status`; acciones en `EditUserModal` (Reenviar, Eliminar,
  Desactivar, Reactivar); estado de invitación bajo `UserStatusPill`; error de dominio en el formulario.
- Corregir P-11 en `docs/planning/pendientes.md` ("PATCH (desactivar)").

### Out of Scope

P-01 · P-02 · eventos SNS de bounce/complaint · borrado/anonimización de datos ("derecho al olvido") ·
tokens de invitación firmados · i18n de plantillas · filtro IP del frontend dev · habilitar SES (es
un paso de configuración posterior).

## Las tres preguntas del repo

1. **¿Qué pierde el usuario?** Un admin ya no puede crear usuarios de dominios externos (hoy podía,
   aunque no entraran). Un desactivado conserva sus datos pero no los ve nadie.
2. **¿Async con el componente desmontado?** Las tres mutaciones nuevas y la creación MUST atarse al
   intento que las originó (precedente RELIABILITY-001); sin `onSuccess` de nivel hook que haga
   `setState`/toast tras cerrar el modal.
3. **¿Controles hacia una URL congelada?** No aplica: todo vive en modales sobre `/users`. Tras
   eliminar, la fila desaparece y el modal MUST cerrarse sin refetch del id borrado.

## Capabilities

### New Capabilities
- `user-invitations`: puerto, contenido del mail, flag e inercia, envío post-commit best-effort,
  estado persistido, reenvío con throttle, PII en logs. **Recomendada como capability propia**: es un
  efecto externo con invariantes propios (remitente, abuso, deliverability) que no son ciclo de vida
  de identidad ni forma de endpoint.

### Modified Capabilities
- `api-endpoints`: `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` (dominio + `invitation`),
  `get-users-gestion-de-org-admin` (campo `invitation`); nuevas rutas de reenviar, borrar, desactivar/reactivar.
- `identity-provisioning`: `revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist` (desactivar
  pasa a tener endpoint); borrado de `pending` y su interacción con self-service.
- `conversation-endpoints`: **inventario normativo de rutas `DELETE`** (:1109) — MUST agregarse en el
  mismo cambio, no solo en el test.
- `frontend-app-shell`: `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia` (MODIFIED, ver abajo),
  `el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion` (:991), tabla (:1273).
- `secrets-config` (`configmaps-config-no-sensible`): claves nuevas.

**Texto normativo que se vuelve falso** (`frontend-app-shell` :1428): se reescribe por estado —
`disabled` → la copia actual, intacta y verdadera; `sent` → "Usuario creado. Le enviamos una
invitación a {email}."; `failed` → creado, no se pudo enviar, reenviar desde el detalle o copiar el
link. "Copiar link", "Listo" y la regla de resolución tardía se conservan en los tres.

## Approach

| Área | Enfoque |
|---|---|
| Backend | Puerto en `ports/`, adapter en `infrastructure/adapters/email/`, composición en `api/dependencies`; settings con validador (patrón `_require_coherent_self_service_provisioning`) |
| Migración | Tres columnas nullable/default; downgrade explícito |
| Infra | Variables `ses_identity_arn`, `ses_configuration_set_arn` en `modules/iam`; vacías = sin statement |
| Chart | `templates/configmaps.yaml`, claves vacías por defecto |
| Frontend | Hooks `useResendInvitation`, `useDeleteUser`, `useSetUserStatus`; confirmación interna de `EditUserModal` |

**Lotes de apply** (≥ ~4 unidades, ≤ ~250k tokens):

| Lote | Contenido |
|---|---|
| 1 | Migración + repo + dominio en `POST` + `DELETE`/desactivar/reactivar + guardas + auditoría + inventario |
| 2 | Puerto + mensaje + adapter SES/null/fake + settings/validador + envío en `POST` + reenvío con throttle |
| 3 | Terraform IAM + chart + values (inerte) + `pendientes.md` |
| 4 | Frontend: tipos, hooks, `NewUserModal`, `EditUserModal`, tabla, error de dominio |

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| Borrar un `pending` con self-service ON **no bloquea**: re-aprovisiona `active` en el login | Alta | Ver pregunta 1; la confirmación lo dice |
| Abuso de reenvío / spam | Media | Destinatario de la fila; UPDATE condicional; mutación obligatoria del throttle |
| Enumeración de emails | Baja | Solo admin con permiso; nunca exponer la respuesta cruda de SES |
| PII en logs | Media | `user_id` + `MessageId`; test sobre el logger raíz real, no `caplog` |
| Carrera activación vs borrado | Media | Lock de fila + `WHERE status='pending'`; test de dos sesiones |
| Último Admin desactivado | Baja | Lock existente; mutación obligatoria |
| SES lento bloquea `POST /users` | Media | Timeouts 3-5 s, `max_attempts=2`; 201 igual |
| UAT "no anda" por sandbox SES o filtro IP | Alta | Runbook; el `failed` muestra el link |

## Rollback Plan

1. `invitation_email_enabled=false` → `NullInvitationMailer`, copia actual (sin deploy de código).
2. Variables SES vacías → `terraform apply` quita el statement.
3. Revertir el commit + `alembic downgrade` a revisión explícita: pierde el historial de envíos
   (pérdida declarada). Los usuarios desactivados siguen `inactive` (estado previo al cambio).

## Dependencies

- **Bloqueante externo solo para habilitar**: checklist SES de `explore.md` (cuenta, región, identidad,
  DKIM/SPF/DMARC, sandbox, cuota, configuration set, permiso Terraform, SCP).
- **Runbook de habilitación**: (1) `ses_identity_arn`/`ses_configuration_set_arn` en `dev.tfvars` →
  `terraform apply`; (2) `invitationSender`, `invitationSenderName`, `sesRegion`, `sesConfigurationSet`
  en `values-dev.yaml`; (3) `invitationEmailEnabled: true`; (4) alta de prueba a una dirección
  verificada (si hay sandbox) y verificar `sent` + `MessageId` en logs.

## Success Criteria

- [ ] Con el flag apagado, `POST /users` responde como hoy más `invitation.status="disabled"` y la copia vigente sigue siendo verdadera.
- [ ] Con el fake, `sent`/`failed` llegan a la UI; un `failed` nunca convierte el 201 en error.
- [ ] Reenvío: 429 en el segundo intento < 60 s y en el sexto en 24 h; los mutantes del throttle dan rojo.
- [ ] Un desactivado recibe 401 en su próximo request y no se re-aprovisiona al loguearse.
- [ ] `DELETE` de un `active` → 409; de un `pending` que se activa en paralelo → 409.
- [ ] Ningún log de auditoría contiene un email.
- [ ] Review 4R (ruta destructiva + permisos + IAM).

## Proposal question round

Resueltas por el usuario el 2026-10-22 (vía el orquestador):

1. **Un `pending` tiene dos acciones**: **Eliminar** (cancela la invitación y borra la fila; la
   confirmación avisa "Si esta persona tiene cuenta de Google de Tekiio, igual va a poder ingresar.") y
   **Desactivar** (la bloquea aunque sea del dominio; reversible con Reactivar).
2. Con el flag apagado, "Reenviar invitación" se **oculta** (no se deshabilita).
3. Remitente `{admin}` sin nombre → "Un administrador"; destinatario sin nombre → "Hola,".
4. Los `pending` existentes fuera de dominio se dejan; la regla aplica solo a altas nuevas.
5. Límites de reenvío: 60 s entre envíos y 5 por 24 h por usuario.
6. Dominios del mensaje de rechazo ordenados alfabéticamente ("tekiio.com o tekiio.com.ar").
