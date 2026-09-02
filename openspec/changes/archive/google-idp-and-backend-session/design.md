# Design — Google como IdP y sesión emitida por el backend

Todas las afirmaciones marcadas **MEDIDO** salen de una sonda ejecutada contra el OAuth client real
de Tekiio el 2026-08-26, no de documentación. La documentación de Google se contradice en este punto
exacto: su discovery doc declara `token_endpoint_auth_methods_supported: [client_secret_post,
client_secret_basic]` — **sin** `none`, el método de los clientes públicos — mientras su guía de
web-server lista `client_secret` como «Optional» y su guía de apps client-side recomienda code+PKCE
desde el browser. Solo la medición resolvió la contradicción.

## Flujo resultante

```
browser                        backend                         Google
   |  login(): arma la URL de autorización con PKCE (verifier en sessionStorage)
   |------------------------------------------------------------>|
   |                          consent (hd=tekiio.com.ar)          |
   |<-- 302 /auth/callback?code=...&state=... ---------------------|
   |
   |  POST /auth/session { code, code_verifier }
   |----------------------------->|
   |                              |  POST /token + client_secret  |
   |                              |------------------------------>|
   |                              |<---- id_token ----------------|
   |                              |  valida firma/aud/hd/exp (OIDCAuthAdapter)
   |                              |  resuelve el usuario por idp_subject
   |                              |  status activo? acceso?
   |                              |  FIRMA su propio token (RS256, 8 h)
   |<-- { session_token } --------|
   |
   |  Authorization: Bearer <session_token>   (todo el resto de la app)
```

El `code_verifier` viaja al backend porque quien hace el intercambio es el backend. Eso NO debilita
PKCE: el verifier sigue siendo secreto de una sola sesión de login, generado en el browser, enviado
por HTTPS una sola vez, y sin él un código interceptado no sirve. Lo que cambia es quién presenta la
pareja al token endpoint.

---

## D1 — El Bearer de la app deja de ser el id_token de Google

**MEDIDO:** intercambio sin secret → `400 invalid_request / client_secret is missing`. Con secret →
`200`. Refresh sin secret → `400`, mismo error. El intercambio no puede ocurrir en el browser sin
publicar el secret en el bundle, así que se muda al backend.

Una vez que el backend está en el camino, devolver el id_token de Google al browser para que lo use
como Bearer no aporta nada y arrastra tres defectos suyos: dura 1 h fija, **no trae `jti` estable**
(por eso `identity-authz-and-areas` eliminó la blacklist) y ata la vida de la sesión de la app al
formato de token de un tercero. El backend emite su propio token.

Efecto colateral bueno: la frontera de auth de la app deja de depender del formato de token de un
IdP externo. `OIDCAuthAdapter` queda usado **solo** dentro del endpoint de intercambio.

## D2 — Sesión de 8 h sin endpoint de refresh

Descartado: BFF completo con cookie httpOnly y refresh tokens de Google. El motivo es mecánico, no
de gusto: **un endpoint de refresh no puede autenticar a quien lo llama.** En el momento de renovar,
el token del browser está vencido — por eso renueva. Un token vencido no autentica nada, así que el
browser necesitaría una credencial aparte y más larga, y el único lugar seguro para eso es una
cookie httpOnly. Eso arrastra CSRF (que hoy no existe porque Bearer no lo necesita), infra de
cookies (el backend tiene **cero** manejo de cookies hoy) y recablear el transporte de auth del
frontend entero.

El atajo de aceptar el id_token vencido validando firma e ignorando `exp` es inadmisible acá
específicamente: sin `jti` estable, un token vencido filtrado se vuelve una credencial de renovación
permanente e irrevocable.

Costo adicional evitado: los refresh tokens de Google tendrían que vivir en la base de identidad,
donde la política `identity_lookup_users` hace las lecturas agnósticas de organización
(`USING (NULLIF(current_setting('app.current_org_id', true), '') IS NULL)`). El 4R anterior ya marcó
ese rol por ver las filas de todas las orgs. Una credencial comprometida expondría la credencial de
renovación de todos los usuarios de todas las organizaciones. Hoy la base no guarda nada que otorgue
identidad en otro sistema, y esta decisión lo mantiene así.

**Lo que se pierde, explícito:** la sesión no persiste entre días. A las 8 h se re-loguea. Si más
adelante hace falta, el BFF sigue siendo posible sin haber pagado nada de más ahora.

## D3 — RS256, y la clave privada solo la tiene el emisor

PRD :117 especifica RS256. Se adopta. Beneficio real además del cumplimiento: verificar necesita
solo la clave pública, así que si otro servicio tiene que validar sesiones no hay que distribuir un
secreto compartido.

Clave en AWS Secrets Manager, junto al client secret de Google, expuesta por el mismo ExternalSecret
(`mobeats-kb-app-secret`). **NUNCA** como build arg del frontend: todo lo que entra por un
`NEXT_PUBLIC_*` termina en el bundle público.

Rotación: pendiente de resolver, declarado como deuda en `tasks.md`. Con RS256 la rotación admite
solapamiento (publicar dos claves públicas, firmar con la nueva), pero este cambio NO lo implementa.

## D4 — El token propio lleva lo MÍNIMO: el resto se resuelve por request

Claims: `iss`, `aud`, `sub` (id del usuario de la app), `jti`, `iat`, `exp`. Y nada más.

NO lleva `org_id`, `project_ids` ni `roles`, contra la letra de PRD :117, porque
`identity-authz-and-areas` ya movió la autorización a la base y meterla de nuevo en el token
reintroduciría exactamente el problema que ese ciclo resolvió: claims que envejecen. Un usuario que
cambia de organización o pierde acceso seguiría presentando un token que dice lo contrario.

## D5 — INVARIANTE DURO: revocación en tiempo real por request

PRD :122 exige que el acceso sea revocable **en tiempo real, sin que el usuario haga logout**. Una
sesión de 8 h es admisible **únicamente** porque el middleware, en CADA request:

1. verifica firma, `iss`, `aud` y `exp` del token propio;
2. resuelve el usuario por `sub` contra la base;
3. rechaza si `users.status != 'active'`;
4. rechaza si `token.iat < users.tokens_valid_from`.

Sin los pasos 3 y 4 la sesión de 8 h VIOLA :122. No son optimizables ni cacheables sin volver a
violarlo. Es el punto que el 4R debe golpear más fuerte.

Mejora respecto de hoy: nuestro token SÍ lleva `jti`, así que la revocación por token individual
vuelve a ser posible en el futuro — con los id_token de Google no lo era.

## D6 — El middleware valida UNA sola forma de token. Nunca las dos.

Riesgo de confusión de tokens. Si el middleware aceptara además id_token de Google, cualquiera que
tenga un id_token emitido para nuestro `client_id` —o sea **cualquier cuenta `tekiio.com.ar`,
incluida una cuyo usuario de la app esté desactivado**— podría autenticarse directo contra la API
salteando los pasos 3 y 4 de D5.

Mitigación: el token propio usa un `iss` y un `aud` PROPIOS, distintos de los de Google, y el
middleware valida exactamente una forma. El camino de validación contra Google queda encerrado en el
endpoint de intercambio. Requiere un test que pruebe que un id_token de Google válido es RECHAZADO
por el middleware.

## D7 — `access_type=offline` NO se pide

No queremos refresh token de Google. No pedirlo significa que no existe uno que filtrar. La sonda lo
pedía a propósito, solo para medir si el refresh funcionaba sin secret.

## D8 — `silentRenew` se retira, no se reemplaza

**MEDIDO:** `X-Frame-Options: DENY` en el authorize endpoint de Google. El silent renew por iframe
no puede funcionar con Google, así que retirarlo no es una regresión contra Google — es borrar
código que sería muerto.

Tres call sites cambian: `providers.tsx` (dos) y `client.ts` en el retry de 401. Un 401 pasa a
significar «vencido o revocado», y ninguno de los dos se recupera sin re-login. **Es un cambio de
comportamiento observable**, no una limpieza: hoy un 401 intenta recuperarse.

## D9 — El frontend es dueño del arranque de PKCE

`login()` arma la URL de autorización y guarda el `code_verifier` él mismo, en vez de
`signinRedirect()`. Motivo: el backend necesita el verifier, y leerlo del stateStore de
oidc-client-ts depende de internals de la librería. El verifier sigue en `sessionStorage`, nunca
`localStorage` (riesgo R6).

Consecuencia declarada: para Google, oidc-client-ts queda aportando **solo** el logout de Keycloak
local. Se deja instalada y se marca la deuda; retirarla es un cambio aparte.

## D10 — El endpoint de intercambio es AGNÓSTICO del IdP

Detectado en el checkpoint del orquestador entre clústeres de B2, no en la planificación
original: cablear el middleware a una sola forma de token **rompe el dev local con Keycloak**.
Hoy `devAutoLogin` obtiene un token de Keycloak por password grant y el middleware lo valida
con `OIDCAuthAdapter`. Si el middleware solo acepta tokens que firmamos nosotros, ese camino
deja de existir, y `tasks.md` no lo mencionaba en ninguna unidad.

Descartado: dejar el camino viejo vivo solo en local. Eso significa **dos validadores según
el entorno**, que es exactamente lo que D6 prohíbe — y un fallback de validación es el agujero
que D6 existe para cerrar. Además el entorno donde el fallback vive es el que menos se audita.

Adoptado: el adaptador de intercambio recibe el **token endpoint desde la configuración**, no
hardcodea el de Google. Keycloak local pasa por el mismo camino y obtiene igual un token
propio. Un solo camino de auth en todos los entornos, que es la propiedad que hace auditable
el diseño. El costo extra es un valor de configuración más, en el mismo lugar donde ya viven
`issuer` y `jwks_uri`.

Consecuencia sobre el alcance: el error del proveedor NO se filtra crudo al cliente. Un
`client_secret is missing` es información de configuración NUESTRA, y con un endpoint
configurable el mensaje podría además nombrar un host interno. Log completo, respuesta
genérica.

## D11 — Dónde SÍ se puede distinguir la causa, y por qué no es un auth oracle

Conflicto detectado al escribir el router: `error_handlers.py` devuelve un 401
**genérico** para toda falla de auth, a propósito, para no dar un oráculo. Pero la
pantalla de login muestra cuatro mensajes distinguibles, y volver a un único mensaje
mudo sería reintroducir exactamente el defecto que ese diseño ya arregló una vez.

La línea no está entre "seguro" y "útil", está entre **antes y después de probar
identidad**:

- **Falla del intercambio o de la validación del id_token** (código inválido, `hd`
  ajeno, firma mala): el llamador NO probó nada. Respuesta 401 genérica, sin código.
  Acá un oráculo sí regalaría información a alguien no autenticado.
- **Denegación de identidad DESPUÉS de un id_token válido** (no hay usuario, cuenta
  inactiva, token viejo): el llamador **ya completó un login de Google con una cuenta
  real del Workspace**. Decirle "tu cuenta está desactivada" no le revela nada que no
  pueda inferir, y es la diferencia entre un mensaje accionable y una pantalla muda.

Implementación: `IdentityResolutionError` gana un `code` legible por máquina, y su
handler lo incluye SIEMPRE, sin caso especial por ruta.

**Revisión de la primera versión de esta decisión, que era más complicada y no más
segura.** Empecé escribiendo que solo `POST /auth/session` expondría el código y que
el middleware seguiría genérico. Al implementarlo se vuelve evidente que la distinción
no hace falta: `IdentityResolutionError` **solo es alcanzable después de un token
válido**. Un token forjado, vencido o con firma mala muere antes, en
`verify_token`, y sale por `_auth_error_handler`, que sigue siendo genérico. Para
llegar a la resolución de identidad hay que presentar un token que NOSOTROS firmamos
para ese usuario, lo que exige haberse logueado como esa persona.

Así que el handler único es correcto, y encima gana algo: una sesión cuyo usuario se
desactiva a mitad de uso deja de recibir un 401 mudo y recibe el motivo.

`_auth_error_handler` NO lleva código, y eso no es una omisión: es la ruta
pre-identidad, donde el llamador todavía no probó nada.

El `code` viaja como **extension member** del Problem Detail, que RFC 7807 permite
explícitamente, en vez de inventar un formato de error paralelo.

Los códigos se mapean sobre los cuatro que el frontend YA sabe mostrar, así que no
hace falta copy nueva:

| Rechazo de `resolve` | Código al cliente |
|---|---|
| cuenta `inactive` | `inactive_account` |
| no existe usuario para ese email | `access_check_failed` — su texto actual ya dice «o que tu cuenta todavía no está dada de alta» |
| `idp_subject` no coincide / `iat` anterior a `tokens_valid_from` | `invalid_token` |
| falla del intercambio o del id_token | `callback_failed` |

## Riesgos residuales

| Riesgo | Estado |
|---|---|
| Confusión de tokens (D6) | Mitigado por `iss`/`aud` propios + test que exige rechazo |
| Rotación de la clave de firma | **Sin resolver.** Deuda declarada, no implementada |
| Clock skew en `exp`/`iat` | A definir en apply: tolerancia explícita, no implícita |
| 8 h es decisión de producto | Configurable por TTL; si un token robado preocupa, se acorta |
| PRD :117 y :75 quedan divergentes | Preexistente. Documentado, no resuelto en este ciclo |
| `openspec/config.yaml` dice «Cognito + Redis blacklist» | Desactualizado. Editar DESPUÉS de `review-start` |
