# Spec: backend-session-tokens

> **Capability:** `backend-session-tokens`
> **Origen:** capability NUEVA, creada al archivar dos cambios encadenados, en este orden:
> 1. `openspec/changes/google-idp-and-backend-session/specs/backend-session-tokens/spec.md` — la
>    creó (`## ADDED Requirements`, 6 requirements / 20 escenarios).
> 2. `openspec/changes/self-service-tekiio-provisioning/specs/backend-session-tokens/spec.md` —
>    `## ADDED Requirements` (+1: verificación por `kid`) y `## MODIFIED Requirements` (supersede
>    `una-configuracion-parcial-de-sesion-no-arranca`, y aporta
>    `la-clave-anterior-se-parsea-y-tiene-que-ser-distinta-de-la-actual` y
>    `el-firmante-no-se-construye-si-no-puede-verificar-lo-que-firma`).
> **Merge:** realizado al archivar los dos cambios (2026-09-02). El orden es load-bearing: la capa 2
> reemplaza el núcleo coherente de CUATRO campos por uno de CINCO (agrega `kid`) y retracta la
> justificación de la ausencia total; mergear la capa 2 antes de la 1 dejaría el núcleo de cuatro
> como texto final.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** ninguna — todo lo que
> sigue a `## Requirements` es normativo. Las citas en bloque dentro de un requirement documentan
> quién lo agregó y por qué; no son requirements aparte.
>
> **Modificado por `sesion-multipestana-y-proyectos-admin`** (carril Grande, archivado el 2026-10-05). **Agrego 1**: `delete-auth-session-revoca-las-sesiones-del-propio-llamante`.
> Delta de origen: `openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/specs/backend-session-tokens/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-05-sesion-multipestana-y-proyectos-admin/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/sesion-multipestana-y-proyectos-admin/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.

| Campo | Valor |
|-------|-------|
| Capability | `backend-session-tokens` |
| Changes | `google-idp-and-backend-session`, `self-service-tekiio-provisioning` |
| Trazabilidad | `design.md` D1, D3, D4, D6, D7 y PRD :117 (capa 1); `proposal.md` Scope §3, Risk #1, Rollback pieza 3 (capa 2) |
| Decisiones resueltas | D6 (UNA sola forma de token válida contra la API); D4 (el token no lleva autorización); Riesgo #1 (el validador de arranque no debe romperse al configurar la segunda clave) |
| ADR relacionados | ADR-038 (supersede ADR-002 y su blacklist — ver `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md`; la capability `jwt-revocation` se borró el 2026-09-07) |
| Archivos afectados | `infrastructure/adapters/auth/session_token_adapter.py`, `ports/session_token_port.py`, `api/settings.py`, `api/dependencies/__init__.py`, `api/routers/auth.py` |
| Habilita | `jwt-middleware` §validacion-de-token-de-sesion (el middleware valida ESTE token), `oidc-jwks-validation` §alcance-de-la-validacion-del-id-token-del-idp |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_session_token_adapter.py apps/backend/tests/unit/test_settings_session_token.py` |

---

## Requirements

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

---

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

---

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

---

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

---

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

---

### Requirement: una-configuracion-parcial-de-sesion-no-arranca

(Previously: el núcleo coherente eran CUATRO campos —clave privada, clave pública, issuer,
audience— y `_require_the_key_pair_to_correspond` validaba el único par existente sin distinguir
"actual" de "anterior". Ahora el núcleo son CINCO —se agrega `kid`— y existe un segundo grupo
opcional, la clave anterior, con su propia regla de coherencia y SIN el chequeo de
correspondencia.)

`Settings` MUST rechazar el arranque del proceso cuando la configuración del firmante de sesión
esté PARCIALMENTE presente: clave privada sin pública, claves sin `iss`/`aud`/`kid`, o un valor que
no tenga forma de bloque PEM. La ausencia TOTAL MUST ser legal, y la razón VIGENTE es el modo
IdP previo al flip: mientras `session_auth_enabled` es false el middleware valida el token del
propio IdP y este firmante no se consulta nunca, así que un conjunto `SESSION_TOKEN_*` vacío es un
estado de despliegue real, no uno a medio terminar.

(La justificación anterior —"el adaptador se embarca sin cablear"— quedó RETRACTADA:
`session_token_adapter.py:15-18` deja registrado que sí está cableado. Se corrige acá porque un
MUST cuya razón declarada caducó invita al próximo lector a borrar el MUST.)

La clave anterior (`session_token_public_key_pem_previous` + `session_token_kid_previous`) MUST
ser un par opcional pero coherente entre sí: configurar una mitad sin la otra MUST rechazar el
arranque igual que una pieza faltante del núcleo. Cuando ambas están presentes, `kid_previous`
MUST ser distinto de `kid` — un conjunto `{kid: clave}` con dos entradas iguales dejaría una clave
inalcanzable sin que nadie lo note.

**El chequeo de correspondencia clave-privada/clave-pública MUST aplicarse SOLO al par de firma
ACTUAL**, nunca a la clave anterior. Una clave pública anterior legítima, publicada solo para
verificar, POR DISEÑO no corresponde a la clave privada actual — validarla igual que el par activo
haría que el proceso se niegue a arrancar en el momento exacto en que se configura una segunda
clave, que es precisamente la falla que este cambio existe para cerrar (Riesgo #1). La forma de PEM
de la clave anterior MUST validarse igual que cualquier otra clave pública configurada, pero eso NO
agota su validación: el requirement `la-clave-anterior-se-parsea-y-tiene-que-ser-distinta-de-la-actual`
(más abajo) agrega que también debe parsear y debe ser distinta de la actual, DER-normalizada —
ninguna de esas dos cosas es el chequeo de correspondencia contra la clave PRIVADA que este párrafo
excluye. El par ACTUAL que no corresponde MUST seguir rechazando el arranque, incluso con una clave
anterior válida configurada: un validador que solo se relaja es un validador que dejó de chequear.

El TTL MUST ser positivo y MUST estar acotado por arriba (sin cambios).

#### Scenario: nada configurado arranca

- **GIVEN** ninguna variable `SESSION_TOKEN_*` seteada
- **WHEN** se construye `Settings`
- **THEN** construye sin error
- _Verificación pytest:_ `test_nothing_configured_boots`

#### Scenario: cualquier pieza del núcleo faltante, con las demás puestas, no arranca

- **GIVEN** una configuración completa del núcleo a la que se le vacía exactamente uno de
  `SESSION_TOKEN_PRIVATE_KEY_PEM`, `SESSION_TOKEN_PUBLIC_KEY_PEM`, `SESSION_TOKEN_ISSUER`,
  `SESSION_TOKEN_AUDIENCE` o `SESSION_TOKEN_KID`
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError` en los cinco casos
- _Verificación pytest:_ `test_partial_configuration_is_rejected`

#### Scenario: una clave del núcleo sin forma de PEM no arranca

- **GIVEN** una configuración completa con `"not-a-pem"` en la clave privada o en la pública
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError`
- _Verificación pytest:_ `test_a_key_that_is_not_pem_shaped_is_rejected`

#### Scenario: la clave anterior y su kid son un par opcional — uno sin el otro no arranca

- **GIVEN** el núcleo completo, y `SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS` seteado sin
  `SESSION_TOKEN_KID_PREVIOUS` (o viceversa)
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError` en los dos casos
- _Verificación pytest:_ `test_previous_key_and_previous_kid_must_be_configured_together`

#### Scenario: la clave pública anterior sin forma de PEM no arranca

- **GIVEN** el núcleo completo, con `SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS = "not-a-pem"` y su
  `kid_previous` seteado
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError`
- _Verificación pytest:_ `test_a_previous_key_that_is_not_pem_shaped_is_rejected_when_configured`

#### Scenario: kid y kid_previous deben ser distintos

- **GIVEN** el núcleo completo con solapamiento, y `SESSION_TOKEN_KID_PREVIOUS` igual a
  `SESSION_TOKEN_KID`
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError`
- _Verificación pytest:_ `test_kid_and_kid_previous_must_differ`

#### Scenario: el par actual que no corresponde sigue sin arrancar, aun con una clave anterior válida

- **GIVEN** una clave pública ACTUAL que no corresponde a la privada ACTUAL, y una clave anterior
  válida y coherente configurada además
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError`
- **AND** una clave anterior válida no puede compensar un par actual roto
- _Verificación pytest:_
  `test_a_noncorresponding_current_key_pair_still_refuses_to_boot_even_with_a_valid_previous_key`

#### Scenario: una clave pública anterior que NO corresponde a la privada actual arranca igual

Este es el escenario que el riesgo #1 de la propuesta nombra explícitamente: sin él, el validador
reescrito podría seguir aplicando la correspondencia a la clave anterior por accidente y el
proceso se negaría a arrancar apenas se configure una segunda clave.

- **GIVEN** una clave pública ANTERIOR que NO corresponde a la privada actual (el caso legítimo:
  fue generada junto a una privada anterior que ya no se conserva), con el par actual sí coherente
- **WHEN** se construye `Settings`
- **THEN** construye sin error
- _Verificación pytest:_
  `test_a_previous_public_key_that_does_not_correspond_to_the_current_private_key_still_boots`

#### Scenario: TTL no positivo, o con pinta de milisegundos, no arranca

- **GIVEN** `SESSION_TOKEN_TTL_SECONDS` en `0`, `-1` o `28800000`
- **WHEN** se construye `Settings`
- **THEN** lanza `ValidationError` en los tres casos
- _Verificación pytest:_ `test_non_positive_ttl_is_rejected`,
  `test_a_ttl_that_looks_like_milliseconds_is_rejected`, `test_the_ttl_cap_itself_is_accepted`

#### Scenario: la configuración completa con solapamiento arranca y expone sus valores

- **GIVEN** el núcleo de cinco variables más las dos de la clave anterior, todas coherentes
- **WHEN** se construye `Settings`
- **THEN** construye sin error y `session_token_kid`/`session_token_kid_previous` valen lo
  configurado
- _Verificación pytest:_ `test_fully_configured_boots`,
  `test_fully_configured_with_overlap_exposes_kid_and_previous_kid`

#### Scenario: un kid presente pero que no es string se rechaza

> Agregado por el ORQUESTADOR: `tasks` detectó que el design (D6) prescribe esta guarda y que
> ningún requirement la respaldaba. Una guarda sin requirement es código que nadie puede verificar
> contra un contrato — el espejo del MUST colgado que este repo persigue.

- **GIVEN** un token cuyo header trae `kid` con un valor que no es string (número, objeto, `null`)
- **WHEN** el verificador busca la clave por `kid`
- **THEN** rechaza el token
- **AND** NO intenta usar ese valor como clave del mapa `{kid: pem}`, que es un modo de crash nombrado
- _Verificación pytest:_ `test_verify_rejects_a_non_string_kid`

---

### Requirement: verificacion-por-kid-con-conjunto-de-confianza

El verificador MUST resolver la clave pública a partir del header `kid` del token (leído SIN
verificar, igual que ya se lee `alg`) contra un conjunto de confianza `{kid: clave_pública}`, en
vez de una única clave fija. El conjunto MUST incluir la clave actual
(`session_token_kid` → `session_token_public_key_pem`) y, cuando esté configurada, la clave
anterior (`session_token_kid_previous` → `session_token_public_key_pem_previous`) — el mecanismo
que permite verificar tokens firmados antes de una rotación mientras se emite ya con la clave
nueva.

Un `kid` ausente o que no resuelve en el conjunto MUST rechazarse con `AuthenticationError` (401),
nunca con un fallback a "probar la única clave conocida": un `kid` desconocido es indistinguible
de un token forjado o de una rotación mal propagada, y ambos merecen el mismo rechazo genérico que
ya usa el resto del verificador.

`issue()` MUST estampar el `kid` de la clave ACTUAL en el header de cada token que emite — nunca
el de la clave anterior, que solo sirve para verificar, no para firmar.

#### Scenario: el token emitido lleva el kid de la clave actual

- **GIVEN** un adaptador con clave actual (`kid=k1`) y clave anterior (`kid=k0`) configuradas
- **WHEN** se emite un token
- **THEN** su header lleva `kid=k1`
- _Verificación pytest:_ `test_issued_token_header_carries_the_current_kid`

#### Scenario: un token firmado con la clave anterior se acepta durante el solapamiento

- **GIVEN** ese mismo adaptador
- **WHEN** se verifica un token firmado con la clave anterior (`kid=k0`)
- **THEN** se acepta
- **AND** esto es lo que permite rotar sin invalidar las sesiones vivas
- _Verificación pytest:_ `test_verify_accepts_a_token_signed_with_the_previous_key_during_overlap`

#### Scenario: un token firmado con la clave actual se sigue aceptando

- **GIVEN** ese mismo adaptador
- **WHEN** se verifica un token firmado con la clave actual (`kid=k1`)
- **THEN** se acepta
- _Verificación pytest:_ `test_verify_still_accepts_a_token_signed_with_the_current_key`

#### Scenario: un kid fuera del conjunto de confianza es rechazado

- **GIVEN** un token con un `kid` que no está en el conjunto de confianza
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError`
- _Verificación pytest:_ `test_verify_rejects_an_unknown_kid`

#### Scenario: un token sin header kid es rechazado, no asignado a la única clave que hay

- **GIVEN** un token sin header `kid`
- **WHEN** se lo verifica
- **THEN** se lanza `AuthenticationError`
- **AND** ausente se trata como desconocido, no como "probar con la única clave configurada"
- _Verificación pytest:_ `test_verify_rejects_a_token_with_no_kid_header`

---

### Requirement: la-clave-anterior-se-parsea-y-tiene-que-ser-distinta-de-la-actual

> Reconciliación del ORQUESTADOR, decidida con el usuario el 2026-09-01. `apply` detectó una
> contradicción REAL entre artefactos y la reportó en vez de resolverla por su cuenta, que es la
> conducta correcta en una frontera de seguridad: el design prescribía este refuso (#9 de 9) mientras
> la versión anterior de este spec decía que la clave anterior valida **por forma de PEM solamente**,
> y ningún escenario la respaldaba. Se resuelve a favor del design, y este requirement es el respaldo
> que faltaba.

Cuando `SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS` está configurada con un valor no vacío, `Settings`
MUST rechazar el arranque si:

1. **No parsea** como clave pública. Una clave anterior no parseable no puede verificar nada, así que
   el solapamiento **no existe** aunque la configuración diga que sí — y el síntoma sería que los
   tokens firmados con la clave vieja empiezan a dar 401 sin que nadie haya rotado nada.
2. Su forma **normalizada a DER coincide con la de la clave pública actual**. Configurar la misma
   clave dos veces hace que la rotación sea un **no-op silencioso**: uno cree que rotó, más tarde
   retira la "anterior" convencido de que cerró la ventana, y todo sigue verificando porque nunca
   hubo dos claves. No se rompe nada, y eso es precisamente el problema — el fallo es invisible, que
   es la clase que los otros validadores de arranque existen para eliminar.

Y MUST NOT exigir que la clave anterior **corresponda** a la privada actual. Ese es el punto entero
del split del validador: una clave anterior legítima nunca va a corresponder con la privada nueva.
Confundir las dos cosas es lo que haría fallar el arranque justo cuando la rotación se configura bien.

Comparar por DER y no por bytes del PEM MUST ser deliberado: el mismo material de clave admite
representaciones PEM distintas (encabezados, saltos de línea, longitud de línea), así que una
comparación textual aprobaría el caso que este requirement rechaza.

#### Scenario: una clave anterior no parseable no arranca

- **GIVEN** `SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS` con un valor no vacío que no parsea
- **WHEN** arranca el proceso
- **THEN** `Settings` rechaza el arranque nombrando esa clave
- **AND** aceptarlo dejaría un solapamiento declarado pero inexistente
- _Verificación pytest:_ `test_settings_rejects_an_unparseable_previous_public_key`

#### Scenario: la clave anterior igual a la actual no arranca

- **GIVEN** una clave anterior cuyo DER coincide con el de la clave pública actual
- **WHEN** arranca el proceso
- **THEN** `Settings` rechaza el arranque
- **AND** el motivo es que la rotación seria un no-op que se lee como real
- _Verificación pytest:_ `test_settings_rejects_a_previous_public_key_equal_to_the_current_one`

#### Scenario: la comparación es por DER, no por texto del PEM

- **GIVEN** la misma clave que la actual, pero con una representación PEM distinta
- **WHEN** arranca el proceso
- **THEN** igual rechaza el arranque
- **AND** este escenario falla si la comparación se hace sobre los bytes del PEM
- _Verificación pytest:_ `test_settings_rejects_the_same_previous_key_under_a_different_pem_encoding`

#### Scenario: una clave anterior legítima SÍ arranca

- **GIVEN** una clave anterior parseable, distinta de la actual, y que NO corresponde a la privada actual
- **WHEN** arranca el proceso
- **THEN** arranca sin error
- **AND** este escenario es el que impide que el refuso de arriba se vuelva demasiado estricto y
  rompa el arranque justo cuando la rotación está bien configurada
- _Verificación pytest:_ `test_settings_accepts_a_legitimate_previous_public_key`

---

### Requirement: el-firmante-no-se-construye-si-no-puede-verificar-lo-que-firma

> Reconciliación del ORQUESTADOR, 2026-09-01. `tasks` marcó esta guarda como "no citada por el spec"
> (tarea 5.9) y quedó sin reconciliar; `sdd-verify` la volvió a encontrar como WARNING. Es el mismo
> hueco que ya cerré para la guarda del `kid` no-string, y se cierra igual: una guarda sin requirement
> es código que nadie puede verificar contra un contrato.

`RS256SessionTokenAdapter` MUST rechazar su propia construcción cuando el `signing_kid` no está entre
las claves de verificación configuradas.

El motivo es el momento, no la condición. Una rotación cableada a medias —firmar con un `kid` cuya
clave no está en el conjunto de verificación— produce un proceso que **emite tokens que él mismo no
puede validar**. Sin esta guarda eso se descubre en la primera request de la primera persona que se
loguee después del deploy, con la forma de un 401 universal; con la guarda se descubre al construir,
que es el punto más temprano posible y el único donde todavía no hay nadie afectado.

MUST fallar en la construcción y NOT en el primer uso: un objeto a medio configurar que se deja
construir es un objeto que alguien va a inyectar, y el `ValueError` deja de ser una precondición para
volverse un error de runtime en un camino caliente.

#### Scenario: un signing_kid ausente del conjunto de verificación no construye

- **GIVEN** un `signing_kid` que no figura entre las claves de verificación
- **WHEN** se construye el adapter
- **THEN** lanza `ValueError` nombrando el `kid` y las claves disponibles
- **AND** el error ocurre en la construcción, no en el primer `issue()` ni en el primer `verify_token()`
- _Verificación pytest:_ `test_init_raises_when_signing_kid_is_not_in_verification_keys`
- **AND** ese test ya existía sin cita (`test_session_token_adapter.py:689`) y ya fija la
  RAZÓN con `match="signing_kid"`, no solo que algo falle. Lo que faltaba era el requirement,
  no la cobertura — grepear la cita antes de escribirla es lo que evitó inventar un duplicado.

---

### Requirement: delete-auth-session-revoca-las-sesiones-del-propio-llamante

`api/routers/auth.py` MUST exponer `DELETE /auth/session`, autenticada con `get_current_claims`. Un
token ausente, vencido o revocado MUST recibir 401 de la dependencia sin que el handler corra.

**Efecto.** MUST subir el piso de revocación **solo de la fila del llamante** —`WHERE id = claims.sub`,
como `mobeats_app` bajo `set_tenant_guc`— a `GREATEST(tokens_valid_from, revocation_floor())`.
`revocation_floor()` MUST ser la misma implementación que usa el cambio de tipo de sujeto (el segundo
siguiente al reloj de la app). `GREATEST` MUST impedir que un piso ya más alto baje.

**Respuesta.** 204 sin cuerpo, también si la escritura no afectó ninguna fila. La ruta no tiene
cuerpo ni parámetros: MUST NOT responder 403, 404, 409 ni 422. Un segundo `DELETE` con el mismo token
MUST recibir 401 (su `iat` quedó bajo el piso). No hay rate limiting.

**Consecuencias del piso al segundo (MUST cumplirse así):** muere todo token del usuario con
`iat <= floor(t)`, incluido uno emitido en ese mismo segundo en otro dispositivo; y un login que
termina en ese mismo segundo recibe 401 en `POST /auth/session`, porque el `iat` del ID token de Google
se compara contra el piso. Reintentar el login funciona. **Pérdida aceptada:** el logout cierra las
sesiones del usuario en todos sus dispositivos.

**Auditoría.** Después del commit, y solo si se actualizó una fila, MUST emitir exactamente una línea
`INFO` en `mobeats_kb.audit`: `session_revoked: org_id=%s user_id=%s via=logout`. Solo
identificadores, nunca el token.

**Inventario de autorización.** La ruta MUST figurar en `_NO_AUTHORIZATION_DECISION` con un motivo que
diga que actúa solo sobre la fila del propio llamante, como `GET /me`. El docstring de `auth.py`
MUST dejar de decir que `POST /auth/session` es la única ruta del router y que el router no tiene
dependencia de autenticación: solo `POST` va sin ella.

#### Scenario: el logout responde 204 y el token del llamante deja de valer

- **GIVEN** un usuario `active` con un token válido
- **WHEN** `DELETE /auth/session` con ese token, y luego cualquier request con el mismo token
- **THEN** 204 sin cuerpo, y la request siguiente recibe 401
- _Verificación pytest (integración):_ `test_delete_auth_session_returns_204_and_revokes_the_callers_token` (`tests/integration/test_auth_session_revocation.py`)

#### Scenario: el piso es el segundo siguiente, con reloj congelado

- **GIVEN** el reloj de la app congelado en `1_800_000_000.4`
- **WHEN** `DELETE /auth/session` y luego se resuelven tokens con `iat` `1_800_000_000` y `1_800_000_001`
- **THEN** el de `…000` (y uno más viejo) recibe 401, y el de `…001` pasa
- _Verificación pytest (integración):_ `test_delete_auth_session_floor_is_the_next_second_with_frozen_clock` (`test_auth_session_revocation.py`)

#### Scenario: un login en el mismo segundo del logout recibe 401

- **GIVEN** el reloj congelado y un logout ya hecho en ese segundo
- **WHEN** termina un login cuyo ID token tiene `iat` igual a ese segundo
- **THEN** `POST /auth/session` responde 401
- _Verificación pytest (integración):_ `test_login_in_the_same_second_as_logout_is_rejected` (`test_auth_session_revocation.py`)

#### Scenario: solo cambia la fila del llamante

- **GIVEN** el llamante, otro usuario de su misma organización y uno de otra organización
- **WHEN** el llamante hace `DELETE /auth/session`
- **THEN** los otros dos conservan su `tokens_valid_from` intacto
- _Verificación pytest (integración):_ `test_delete_auth_session_touches_only_the_callers_row` (`test_auth_session_revocation.py`)

#### Scenario: un piso ya más alto no baja

- **GIVEN** un usuario con `tokens_valid_from` sembrado en el futuro
- **WHEN** hace `DELETE /auth/session` con un token emitido después de ese piso
- **THEN** `tokens_valid_from` no cambia
- _Verificación pytest (integración):_ `test_delete_auth_session_never_lowers_a_higher_floor` (`test_auth_session_revocation.py`)

#### Scenario: sin bearer, o con un token ya revocado, responde 401 y no escribe

- **GIVEN** una request sin `Authorization`, o un segundo `DELETE` con el mismo token
- **WHEN** `DELETE /auth/session`
- **THEN** 401, y la fila del usuario no cambia
- _Verificación pytest (integración):_ `test_delete_auth_session_without_a_valid_bearer_is_401_and_writes_nothing` (`test_auth_session_revocation.py`)

#### Scenario: una línea de auditoría tras el commit, ninguna sin fila

- **GIVEN** el logger raíz real capturado con `capsys` (nunca `caplog`)
- **WHEN** `DELETE /auth/session` actualiza la fila, y en otra corrida no actualiza ninguna
- **THEN** la primera deja exactamente una línea `session_revoked: … via=logout` y la segunda ninguna
- _Verificación pytest (integración):_ `test_delete_auth_session_audit_line_after_commit_and_none_without_a_row` (`test_auth_session_revocation.py`)

#### Scenario: la ruta figura razonada en el inventario de autorización

- **GIVEN** la app con `DELETE /auth/session` registrada
- **WHEN** corre el guardián de decisiones de autorización
- **THEN** la ruta figura en `_NO_AUTHORIZATION_DECISION` con su motivo, y el guardián queda verde
- _Verificación pytest:_ `test_every_route_carries_an_authorization_decision` — test EXISTENTE (`tests/unit/test_require_dependency.py`), sin cambios en su cuerpo
