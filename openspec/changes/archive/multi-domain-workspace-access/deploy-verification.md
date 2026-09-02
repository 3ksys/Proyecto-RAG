# Verificación post-deploy — multi-domain-workspace-access

## Por qué existe este archivo

El único chequeo de login post-deploy documentado
(`openspec/changes/google-idp-and-backend-session/runbook-flip-to-google.md` §3, "Verificar el
login real") prescribe **una cuenta `@tekiio.com.ar`**. Ese es el dominio que **ya funcionaba
antes** de este cambio.

Una verificación que ejercita solo el dominio previamente funcional **no puede distinguir** "el
segundo dominio quedó admitido" de "el segundo dominio sigue rechazado": pasa idéntico en los dos
casos. Es decir: el chequeo documentado es ciego exactamente donde está el cambio. Este cambio no
traía ningún artefacto de verificación propio, y este archivo es ese artefacto.

## El chequeo

**MUST usar una cuenta del dominio NUEVO** — `tekiio.com`, no `tekiio.com.ar`. La cuenta real cuyo
rechazo motivó este cambio es **`prueba.mobeats@tekiio.com`**; es la que hay que usar.

Un login con `@tekiio.com.ar` **no cuenta como verificación de este cambio**. Sirve como control
de no-regresión (el dominio viejo sigue entrando), y hay que hacerlo también, pero **después** y
sin confundirlo con la verificación.

1. **Antes de probar el login, confirmar el set efectivo en el log de arranque del api.** Es la
   única confirmación de que el string del ConfigMap se parseó como se quiso. La línea es:

   ```
   INFO mobeats_kb.api.main effective Google Workspace domain set for the `hd` check: ('tekiio.com.ar', 'tekiio.com')
   ```

   Tiene que mostrar **DOS entradas**. Si muestra una sola —por ejemplo
   `('tekiio.com.ar tekiio.com',)`— el valor se escribió mal (separado por espacios, o como
   secuencia YAML): la guarda de arranque **no** se dispara con un valor mal formado pero no vacío,
   así que el pod arranca sano y todos los logins de Google fallan. Formato correcto y modos de
   falla: `charts/mobeats-kb/templates/configmaps.yaml` (`GOOGLE_WORKSPACE_HD`).

2. **Login con `prueba.mobeats@tekiio.com`.** Debe completar el flujo del runbook §3: redirección a
   `accounts.google.com`, vuelta por `/auth/callback`, `POST /auth/session` con **200** y
   `session_token` en la respuesta.

3. **Si falla, la línea del api que lo confirma** (el frontend solo muestra
   `/login?error=callback_failed`; el motivo está a propósito solo en el log):

   ```
   WARNING mobeats_kb.auth auth failure on /auth/session: account is not part of any of the configured Workspace domains ('tekiio.com.ar', 'tekiio.com') (token hd='tekiio.com')
   ```

   Ese mensaje enumera **todos** los dominios configurados y el `hd` del token, así que distingue
   las tres causas sin adivinar: dominio no listado, `hd` que no coincide con ninguno (typo en una
   entrada), o valor mal parseado. Sale de
   `OIDCAuthAdapter._require_workspace_domain` y lo emite `api/error_handlers.py`
   (`_auth_error_handler`, logger `mobeats_kb.auth`).

4. **Control de no-regresión, después:** un login con una cuenta `@tekiio.com.ar` sigue entrando.

5. **Cuenta personal (opcional, control negativo):** una `@gmail.com` debe seguir siendo rechazada,
   con un mensaje que dice que el token no trae `hd` y **no** dice "missing required claim".

## Qué NO verifica este chequeo

- No cubre el auto-aprovisionamiento por sí mismo. Con `selfServiceOrgId` seteado, el primer login
  de `prueba.mobeats@tekiio.com` **crea** su fila `users` con `status='active'` y un grant
  `role='viewer'` de org. Radio de impacto y cómo desaprovisionar: `infra/secrets/README.md` §7.3
  —que ahora abarca **los dos** dominios, no uno—.
- No cubre normalización de mayúsculas ni el punto final del FQDN: el `hd` se compara tal cual
  (deuda declarada, RISK-003). El valor desplegado es minúscula y la dirección de falla es
  fail-closed, así que no hay defecto vivo; cambiar la semántica de matching de una frontera de
  autenticación merece su propia decisión.

## EJECUTADO — 2026-09-02

**Resultado: PASA.** Login exitoso con `prueba.mobeats@tekiio.com` en dev, sobre el merge de este
cambio en `dev` (`bf2c077`). Este archivo pasa de procedimiento pendiente a registro.

Se verificaron **dos** cosas de un saque, y la segunda no estaba prevista acá: fue la **primera
ejecución real del auto-aprovisionamiento**, que se embarcó en `self-service-tekiio-provisioning` y
hasta hoy nunca había corrido —todos los logins anteriores eran de usuarios ya aprovisionados—.

### Evidencia contra la base

`GET /me` ya prueba que la fila existe: se sirve desde Postgres, y el token de sesión solo lleva
`iss/aud/sub/jti/iat/exp`, así que `display_name`, `email` y `roles` no pueden venir de otro lado.
Además `status='active'` con el CHECK `users_active_requires_idp_subject` garantiza a nivel de
esquema que hay `idp_subject`.

Lo que `/me` **no** puede dar es la procedencia, porque ningún endpoint expone `granted_via`
(la query de `GET /users` selecciona solo `scope_type, collection_id, area_id, role`). Consultado
directo:

```
[control] sin GUC -> 0 filas    (RLS filtrando)
[real]    con GUC -> 1 fila
  status=active   tiene_idp_subject=True
  granted_via='self_service'   granted_by IS NULL   scope_type='org'   role='viewer'
  activated_at      = 13:37:17.998937
  tokens_valid_from = 13:37:17
```

`granted_via='self_service'` distingue el alta automática de `'admin'` (POST /users) y de
`'bootstrap'` (el CLI). **El control de dos líneas es lo que hace interpretable el resultado**: con
solo la consulta del GUC, cero filas sería ambiguo —"no existe" y "RLS me filtra" se ven igual—.
`control 0` + `real 1` prueba existencia Y que RLS no está bypasseado; `control 1` habría significado
RLS roto.

Para repetirlo hace falta `APP_DATABASE_URL` (rol `mobeats_app`): `IDENTITY_DATABASE_URL`
(`mobeats_identity`) **no sirve**, tiene grant de columnas sobre `users` y ninguno sobre
`role_grants`. Y el GUC es obligatorio con cualquier rol, porque `tenant_isolation_role_grants` no
tiene la excepción de GUC-nulo que sí tiene `identity_lookup_users`.

### Un borde que este login ejerció, y que solo cubre la integración

`tokens_valid_from` es `to_timestamp(:iat)` —precisión de segundo, del `iat` entero del JWT— mientras
`activated_at` es `now()` con microsegundos. De ahí la diferencia de forma arriba.

La guarda del piso de revocación (`identity_adapter.py:488`) es `iat < int(tokens_valid_from
.timestamp())`. **No** la llama `_provision`; la llaman `_resolve_existing` y `resolve_by_user_id`,
que corre en **cada request de cada usuario**. Así que el primer login aprovisiona sin tocarla y la
request siguiente sí la toca. Con los datos de arriba, el provisioning terminó en el segundo 17 a
`.998937`, o sea que el token de sesión se emitió dentro del **mismo segundo 17**: con `<=` en vez de
`<`, `17 <= 17` habría rechazado la primera request post-login.

**Mutación corrida el 2026-09-02** (`<` → `<=`, aplicación verificada por `sed`, revertida con `cp`
desde backup y confirmada byte-idéntica por md5):

| tier | resultado |
|---|---|
| `tests/unit/test_identity_adapter_guards.py` | **sobrevive** — 9 passed, exit 0 |
| `tests/integration/test_identity_provisioning.py` | **muere** — 5 failed, exit 1 |

El borde **está cubierto y no hizo falta ningún fix**, pero la cobertura vive **solo en la capa de
integración** —entre los que fallan está `test_provisioned_user_survives_database_clock_ahead_of_app_clock`—.
Consecuencia operativa: sin el daemon de Docker esos tests se auto-saltean, así que el mutante
sobrevive en silencio. Es exactamente lo que la regla 1 del `CLAUDE.md` existe para prevenir, y acá
tiene un caso concreto que la respalda.
