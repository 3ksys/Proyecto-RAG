# Delta for backend-session-tokens

> Capability NUEVA. Trazabilidad: `design.md` D1, D3, D4, D6, D7 y PRD :117.
>
> Existe porque una medición invalidó el supuesto sobre el que estaba construida la auth
> del frontend: Google rechaza el intercambio de código sin `client_secret`
> (`400 invalid_request / client_secret is missing`, y el mismo error en el refresh), así
> que el intercambio se muda al backend y el backend emite su propio token de sesión.
>
> Los requirements de acá son los que hacen VERIFICABLE lo que de otro modo quedaría solo
> en la prosa de `design.md`. Ese es el punto: un invariante que vive únicamente en un
> documento de diseño es un invariante que nada verifica.

## ADDED Requirements

### Requirement: token-de-sesion-firmado-con-rs256

El backend MUST firmar su propio token de sesión con **RS256** (PRD :117). El adaptador MUST
mantener una allowlist de algoritmos de UN elemento y MUST rechazar cualquier otro `alg`
**ANTES** de entregar la clave al decodificador.

La clave privada MUST provenir de la configuración y MUST NOT viajar como build arg del
frontend: todo lo que entra por un `NEXT_PUBLIC_*` termina en el bundle público.

El orden importa y no es un detalle de estilo. Si el rechazo por algoritmo ocurriera
*después* de resolver la clave, la clave ya habría sido usada en el rol equivocado — que es
exactamente el ataque de confusión de algoritmos.

#### Scenario: un token emitido por el backend se verifica y devuelve su sujeto

- **GIVEN** un adaptador configurado con un par de claves RSA, `iss`, `aud` y TTL
- **WHEN** se emite un token para `user_id` y se lo verifica
- **THEN** los claims devueltos llevan `sub == user_id`
- **AND** llevan un `jti` no vacío
- **AND** el `exp` de los claims coincide con el `expires_at` devuelto al emitir
- _Verificación pytest:_ `test_issued_token_verifies_and_carries_the_user_id`

#### Scenario: cada token emitido lleva un jti distinto

- **GIVEN** dos emisiones consecutivas para el mismo `user_id`
- **WHEN** se leen sus claims
- **THEN** los `jti` son distintos
- **AND** por lo tanto la revocación por token individual tiene una clave sobre la que operar
- _Verificación pytest:_ `test_two_issued_tokens_have_different_jti`

#### Scenario: el token sin firmar (alg=none) es rechazado

- **GIVEN** un JWS no asegurado con `alg=none` y un payload por lo demás válido
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError`
- _Verificación pytest:_ `test_verify_rejects_the_unsigned_alg_none_token`

#### Scenario: HS256 firmado con la clave PÚBLICA es rechazado

- **GIVEN** un JWS forjado a mano con `alg=HS256`, usando el PEM público como secreto HMAC
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError`
- **AND** el rechazo no depende de la firma: la clave pública no es secreta, así que aceptar
  HS256 permitiría a cualquiera emitir una sesión válida para cualquier `user_id`
- _Verificación pytest:_ `test_verify_rejects_hs256_signed_with_the_public_key`

#### Scenario: el algoritmo prohibido se rechaza ANTES de llamar a decode

- **GIVEN** un token con un `alg` fuera de la allowlist
- **AND** un espía instalado sobre `jwt.decode`
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError`
- **AND** `jwt.decode` fue invocado CERO veces
- **AND** esto es lo único que distingue "rechazado por la allowlist" de "rechazado por el
  decodificador", porque ambos producen el mismo resultado observable
- _Verificación pytest:_ `test_prohibited_alg_is_rejected_before_decode_is_ever_called`

### Requirement: el-token-de-sesion-no-lleva-autorizacion

El token de sesión MUST llevar exactamente `iss`, `aud`, `sub`, `jti`, `iat` y `exp`, y MUST
NOT llevar `org_id`, `project_ids`, `roles` ni `email`.

Esto contradice deliberadamente la letra de PRD :117 («claims incluyen `org_id`,
`project_ids[]`, `roles[]`»), porque `identity-authz-and-areas` ya movió la autorización a
la base de datos. Reintroducirla en un token de 8 h traería de vuelta el problema que ese
ciclo resolvió: un usuario que cambia de organización o pierde acceso seguiría presentando
un token que afirma lo contrario durante horas.

`verify_token` MUST devolver `org_id`, `project_ids` y `roles` VACÍOS. Vacío además es el
valor fail-safe: no otorga nada, así que un consumidor que por error usara estos campos en
vez de la identidad resuelta quedaría denegado, no sobre-privilegiado.

#### Scenario: los campos de autorización vuelven vacíos

- **GIVEN** un token de sesión válido
- **WHEN** se lo verifica
- **THEN** `claims.org_id` es `""`, `claims.project_ids` es `()` y `claims.roles` es `{}`
- _Verificación pytest:_ `test_verify_leaves_authorization_fields_empty`

#### Scenario: los claims de autorización están AUSENTES del payload, no solo ignorados

- **GIVEN** un token recién emitido
- **WHEN** se leen sus claims sin verificar
- **THEN** `org_id`, `project_ids`, `roles`, `roles_json` y `email` no están presentes
- **AND** verificar solo que `Claims` vuelve vacío no alcanzaría: eso pasaría igual si el
  payload los cargara y el mapeo los descartara. Ausente es el contrato.
- _Verificación pytest:_ `test_issued_token_carries_no_authorization_claims`

### Requirement: un-id-token-de-google-nunca-autentica-contra-la-api

El verificador del token de sesión MUST rechazar un ID token de Google, incluso uno con firma
válida. El token propio MUST usar un `iss` y un `aud` PROPIOS, distintos de los de Google, y
el verificador MUST validar exactamente UNA forma de token.

Este es el riesgo de seguridad principal del cambio (`design.md` D6). Si el verificador
aceptara ambas formas, cualquier cuenta `tekiio.com.ar` con un ID token emitido para nuestro
`client_id` — **incluida una cuyo usuario de la aplicación esté `inactive`** — podría
autenticarse directo contra la API, salteando el chequeo per-request de estado y
`tokens_valid_from` que exige PRD :122.

#### Scenario: un token con la forma de un ID token de Google es rechazado

- **GIVEN** un token con `iss` de Google, `aud` del client ID de Google, y claims `email`/`hd`
- **AND** firmado con NUESTRA clave privada, de modo que la firma no es lo que lo rechaza
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError`
- _Verificación pytest:_ `test_verify_rejects_a_token_shaped_like_a_google_id_token`

#### Scenario: issuer equivocado con audience correcto es rechazado

- **GIVEN** un token válido en todo salvo el `iss`
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError`
- **AND** este escenario existe porque el anterior cambia `iss` Y `aud` a la vez, así que
  cualquiera de los dos chequeos alcanza para que pase — o sea que ninguno quedaba
  individualmente verificado. La mutación lo demostró.
- _Verificación pytest:_ `test_verify_rejects_a_wrong_issuer_with_the_right_audience`

#### Scenario: audience equivocado con issuer correcto es rechazado

- **GIVEN** un token válido en todo salvo el `aud`
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError`
- _Verificación pytest:_ `test_verify_rejects_a_wrong_audience_with_the_right_issuer`

### Requirement: rechazo-fail-closed-de-tokens-invalidos

El verificador MUST rechazar, con `AuthenticationError` y nunca con un error 500: un token
expirado, un payload manipulado, un token firmado por otra clave, un token al que le falte
CUALQUIERA de los claims requeridos, un `sub` o un `jti` en blanco, y una cadena que no sea
un JWT.

La lista de claims requeridos MUST incluir `iss` y `aud`. No es simetría: rechazar un valor
EQUIVOCADO de `iss`/`aud` ocurre de forma incondicional dentro de python-jose, así que esos
casos parecían cubiertos; rechazar un token que los OMITE no ocurre solo — `_validate_aud`
retorna temprano ante la ausencia, que es la razón por la que `require_aud` está puesto.

#### Scenario: cada claim requerido, uno por vez

- **GIVEN** un payload válido al que se le quita exactamente un claim de
  `iss`/`aud`/`sub`/`jti`/`iat`/`exp`
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError` en los seis casos
- _Verificación pytest:_ `test_verify_rejects_a_token_missing_a_required_claim`

#### Scenario: un jti en blanco es rechazado

- **GIVEN** un token cuyo `jti` es solo espacios
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError`
- **AND** un `jti` técnicamente presente pero vacío es lo que rompería en silencio la
  revocación por token, que es lo único que este token tiene y el de Google no
- _Verificación pytest:_ `test_verify_rejects_a_blank_jti`

#### Scenario: basura que no es un JWT da 401, no 500

- **GIVEN** la cadena `"not-a-jwt"` como Bearer
- **WHEN** se la verifica
- **THEN** se lanza `AuthenticationError`
- _Verificación pytest:_ `test_verify_rejects_garbage_that_is_not_a_jwt`

#### Scenario: token expirado, manipulado o firmado con otra clave

- **GIVEN** un token expirado / con el payload sustituido / firmado con una clave ajena
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError` en los tres casos
- _Verificación pytest:_ `test_verify_rejects_an_expired_token`,
  `test_verify_rejects_a_tampered_payload`,
  `test_verify_rejects_a_token_signed_by_a_different_key`

### Requirement: tolerancia-de-clock-skew-explicita-y-verificada

El verificador MUST pasar una tolerancia de desfase de reloj EXPLÍCITA a la librería, en vez
de confiar en su default. La verificación MUST demostrar que ese valor **cambia un
resultado**, no solamente que está seteado.

El motivo es una cicatriz de este repo: una opción configurada pero ignorada es un no-op
silencioso, y ya se embarcó una (`pkce_method` en oidc-client-ts, tapada por un
`@ts-expect-error` falso). Asertar que la opción está presente no distingue "la librería la
respeta" de "la librería la descarta".

**Hallazgo relacionado, medido con sonda sobre python-jose 3.5.0:** `verify_exp`,
`verify_iss` y `verify_aud` son INERTES mientras el `require_*` correspondiente esté activo —
con la opción apagada el token se rechaza igual. Los operativos son los `require_*` y los
argumentos `issuer=`/`audience=`. Esas tres opciones MUST NOT describirse como el control.

#### Scenario: un token vencido por menos que la tolerancia se acepta, por más se rechaza

- **GIVEN** un adaptador con 120 s de tolerancia
- **WHEN** se verifica un token vencido hace 30 s
- **THEN** se acepta
- **WHEN** se verifica un token vencido hace 600 s
- **THEN** se lanza `AuthenticationError`
- **AND** las dos mitades son necesarias: solo la primera pasaría si la librería ignorara la
  tolerancia y el token todavía fuera válido; solo la segunda pasaría si la tolerancia fuera
  infinita
- _Verificación pytest:_ `test_clock_skew_leeway_is_actually_applied`

### Requirement: una-configuracion-parcial-de-sesion-no-arranca

`Settings` MUST rechazar el arranque del proceso cuando la configuración del firmante de
sesión esté PARCIALMENTE presente: clave privada sin pública, claves sin `iss` o sin `aud`, o
un valor que no tenga forma de bloque PEM. La ausencia TOTAL MUST ser legal, porque el
adaptador se embarca sin cablear (`design.md` D6 y el docstring del adaptador).

El TTL MUST ser positivo y MUST estar acotado por arriba. La cota no es una opinión de
producto sobre la duración de una sesión: cubre la confusión de segundos con milisegundos,
que es la falla realista — `28800000` al lado de `28800` emitiría tokens válidos por 333 días
y nada más abajo objetaría.

Una configuración parcial arranca bien y falla en el PRIMER login, que es el peor lugar para
descubrirla: el operador ve un login roto y ningún error de configuración en ninguna parte.

#### Scenario: nada configurado arranca

- **GIVEN** ninguna variable `SESSION_TOKEN_*` seteada
- **WHEN** se construye `Settings`
- **THEN** construye sin error
- **AND** este es el control positivo del requirement entero: sin él, un validador que
  exigiera las claves incondicionalmente pasaría todos los escenarios de rechazo mientras
  rompe todos los despliegues existentes
- _Verificación pytest:_ `test_nothing_configured_boots`

#### Scenario: cualquier pieza faltante con las otras puestas no arranca

- **GIVEN** una configuración completa a la que se le vacía exactamente uno de
  `SESSION_TOKEN_PRIVATE_KEY_PEM`, `SESSION_TOKEN_PUBLIC_KEY_PEM`, `SESSION_TOKEN_ISSUER` o
  `SESSION_TOKEN_AUDIENCE`
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError` en los cuatro casos
- _Verificación pytest:_ `test_partial_configuration_is_rejected`

#### Scenario: una clave sin forma de PEM no arranca

- **GIVEN** una configuración completa con `"not-a-pem"` en la clave privada o en la pública
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError`
- **AND** el chequeo es de FORMA, no de parseo: parsear material criptográfico pondría una
  dependencia de `cryptography` en `api/`, y la frontera hexagonal la mantiene en
  `infrastructure/`
- _Verificación pytest:_ `test_a_key_that_is_not_pem_shaped_is_rejected`

#### Scenario: TTL no positivo, o con pinta de milisegundos, no arranca

- **GIVEN** `SESSION_TOKEN_TTL_SECONDS` en `0`, `-1` o `28800000`
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError` en los tres casos
- **AND** el tope exacto (24 h) SÍ se acepta, que es el control positivo de la cota: sin él,
  apretarla a un valor inusable dejaría verdes todos los rechazos
- _Verificación pytest:_ `test_non_positive_ttl_is_rejected`,
  `test_a_ttl_that_looks_like_milliseconds_is_rejected`, `test_the_ttl_cap_itself_is_accepted`

#### Scenario: la configuración completa arranca y expone sus valores

- **GIVEN** las cinco variables `SESSION_TOKEN_*` seteadas coherentemente
- **WHEN** se construye `Settings`
- **THEN** construye sin error y `session_token_issuer` / `session_token_ttl_seconds` valen lo
  configurado
- _Verificación pytest:_ `test_fully_configured_boots`,
  `test_issue_sets_exp_from_the_configured_ttl`
