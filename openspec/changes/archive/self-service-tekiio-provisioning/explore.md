# Exploración — self-service-tekiio-provisioning

> Fase `sdd-explore`, 2026-09-01. Agente `sdd-explore` (sonnet), 8,7 min, 174.448 tokens, 48 tool uses.
> Espejo de hibrido del topic Engram `sdd/self-service-tekiio-provisioning/explore` (#2340).
> Este archivo lo escribió el ORQUESTADOR: el tipo de agente `sdd-explore` no tiene herramienta
> de escritura, así que no podía producirlo. Error de routing mío, no del agente.

## Estado actual

El login es un único punto de entrada: `POST /auth/session` (`api/routers/auth.py:96-129`) intercambia
el código, verifica el ID token con `OIDCAuthAdapter.verify_token` (`hd` y `email_verified` exigidos
en `oidc_adapter.py:398-461`), y llama `resolver.resolve(email=..., sub=..., iat=..., raw=claims.raw)`.
`PostgresIdentityAdapter.resolve()` hace la lectura en dos pasos: (A) `_lookup(email)` como
`mobeats_identity` sin GUC; (B) cambia a `mobeats_app` con el GUC seteado.

## Contradicciones con el brief

**Ninguna.** El agente verificó de forma independiente cada decisión que el brief daba por resuelta y
cada corrección al topic de init, con evidencia `file:line`, y todas se sostienen.

Salvedad declarada por el agente: sin herramienta de shell no pudo verificar el hash `ef4cd9d` que el
brief citaba; el código es consistente con esa historia de todos modos.

## Q1 — el INSERT bajo RLS

`mobeats_identity` NO puede escribir (GRANT de SELECT solamente). `mobeats_app` sí, con
`WITH CHECK (org_id = GUC)`. El precedente es `POST /users`: el `claims.org_id` del admin setea el GUC
antes de los dos INSERT, en una transacción.

**El hallazgo que simplifica el diseño:** el único llamador de `resolve()` ya tiene el `hd` verificado
y el `name` del perfil de Google (el frontend pide `scope: "openid profile email"`). Con un solo
dominio y una sola org, el `org_id` sale de configuración y **no hace falta ninguna lectura nueva**.

**Riesgo NUEVO, no estaba en el brief:** carrera sobre el UNIQUE de `users.email` con dos primeros
logins concurrentes. Necesita el mismo patrón de capturar `IntegrityError` y releer que ya usa
`_activate_pending`.

## Q2 — provenance del grant auto-creado

`role_grants.granted_by uuid NULL` ya existe (verificado por el orquestador:
`20260824_0002:229`, con `FOREIGN KEY (granted_by, org_id) REFERENCES users(id, org_id)`).
`POST /users` siempre setea un `granted_by` real; el bootstrap CLI lo deja NULL y siempre con
`role='org_admin'`.

Entonces `role='viewer' AND scope_type='org' AND granted_by IS NULL` es identificable **sin migración**.
Pero es una coincidencia de dos NULL, no una garantía del esquema. Alternativa explícita si eso resulta
frágil: `granted_via text NOT NULL DEFAULT 'admin' CHECK (IN ('admin','bootstrap','self_service'))`.

**Decisión abierta (a): `granted_by IS NULL` implícito vs. agregar `granted_via`.**

## Q3 — superficie de rotación de clave

No hay endpoint JWKS: un solo par PEM de punta a punta. `issue()` no pone `kid`.

**`settings.py:948` `_require_the_key_pair_to_correspond` hay que REESCRIBIRLO, no extenderlo**
(verificado por el orquestador). Deriva la pública de la privada y compara; con solapamiento una
pública "anterior" legítima nunca va a coincidir con la privada actual, así que el arranque fallaría
justo cuando se configure la segunda clave.

Archivos para el solapamiento: `api/settings.py` (campos `kid`/`kid_previous`/`public_key_pem_previous`
y validador reescrito), `session_token_adapter.py` (`kid` en el header al emitir, mapa `{kid: pem}` al
verificar), `api/dependencies/__init__.py:199-210`,
`infra/secrets/40-external-secret-app.yaml:61-90`, `charts/mobeats-kb/templates/configmaps.yaml:209-214`.
El dev local no cablea material de token de sesión: no se ve afectado.

## Q4 — superficie de display_name

Confirmado: el GRANT de columnas de `mobeats_identity` no incluye `display_name`.

Siguiendo la plantilla con la que se agregó `email`: migración aditiva `GRANT SELECT (display_name)`,
la columna en los dos SELECT de lookup, campo requerido en `ResolvedIdentity`, los 6 sitios de
construcción (adapter + 5 archivos de test), un `get_current_identity_display_name` espejo del de
email, y `MeResponse`/`get_me`. Nada más se perturba.

## Q5 — el mapeo hd → org

Hoy no existe. Hay `google_workspace_hd` (un string) y un `DEFAULT_ORG_ID` duplicado en dos scripts.
Lo natural es un campo hermano en `Settings`, validado junto con `google_workspace_hd`, **no una tabla**:
una tabla de una fila sería la misma "estructura inerte" que este repo ya rechazó para
`app.current_project_ids`. Un segundo dominio u org exigiría convertirlo en tabla — deuda nombrada y
previsible.

## Recomendación del agente

Auto-aprovisionar **inline dentro de `PostgresIdentityAdapter.resolve()`**, en la rama de
`CODE_UNKNOWN_USER`, reusando la transacción y el patrón de `IntegrityError` que ya tiene. Mantiene
UNA sola implementación de "identidad + permisos", que es un invariante que este repo repite, en vez de
un segundo método de puerto que podría divergir.

**Decisión abierta (b): insertar el usuario nuevo directamente como `active` vs. reusar el camino
`pending` → `active`.** El agente argumenta `active` porque el `sub` ya viene verificado.

## Listo para propose

Sí, sin incógnitas bloqueantes. Las dos decisiones abiertas (a) y (b) pasan a propose/design en vez de
quedar implícitas.
