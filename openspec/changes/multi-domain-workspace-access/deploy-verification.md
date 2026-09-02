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
