# Delta for backend-session-tokens

> Trazabilidad: `proposal.md` Scope §3, Approach, Risk #1 (Boot validator becomes actively wrong),
> Rollback Plan (pieza 3), Success Criteria.
>
> Este delta se APILA sobre `openspec/changes/google-idp-and-backend-session/specs/backend-
> session-tokens/spec.md` (aún no archivado). `token-de-sesion-firmado-con-rs256` (algoritmo RS256,
> allowlist de un elemento) y las demás requirements de rechazo fail-closed NO cambian — el
> solapamiento de claves es ortogonal al algoritmo y a la validación de claims. Lo que cambia es
> CÓMO se elige la clave de verificación (antes: una fija; ahora: por `kid` contra un conjunto) y
> qué acepta el validador de arranque.

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: una-configuracion-parcial-de-sesion-no-arranca

(Previously: el núcleo coherente eran CUATRO campos —clave privada, clave pública, issuer,
audience— y `_require_the_key_pair_to_correspond` validaba el único par existente sin distinguir
"actual" de "anterior". Ahora el núcleo son CINCO —se agrega `kid`— y existe un segundo grupo
opcional, la clave anterior, con su propia regla de coherencia y SIN el chequeo de
correspondencia.)

`Settings` MUST rechazar el arranque del proceso cuando la configuración del firmante de sesión
esté PARCIALMENTE presente: clave privada sin pública, claves sin `iss`/`aud`/`kid`, o un valor que
no tenga forma de bloque PEM. La ausencia TOTAL MUST ser legal, porque el adaptador se embarca sin
cablear.

La clave anterior (`session_token_public_key_pem_previous` + `session_token_kid_previous`) MUST
ser un par opcional pero coherente entre sí: configurar una mitad sin la otra MUST rechazar el
arranque igual que una pieza faltante del núcleo. Cuando ambas están presentes, `kid_previous`
MUST ser distinto de `kid` — un conjunto `{kid: clave}` con dos entradas iguales dejaría una clave
inalcanzable sin que nadie lo note.

**El chequeo de correspondencia clave-privada/clave-pública MUST aplicarse SOLO al par de firma
ACTUAL**, nunca a la clave anterior. Una clave pública anterior legítima, publicada solo para
verificar, POR DISEÑO no corresponde a la clave privada actual — validarla igual que el par activo
haría que el proceso se niegue a arrancar en el momento exacto en que se configura una segunda
clave, que es precisamente la falla que este cambio existe para cerrar (Riesgo #1). La clave
anterior MUST validarse solo por forma de PEM, igual que cualquier otra clave pública configurada.
El par ACTUAL que no corresponde MUST seguir rechazando el arranque, incluso con una clave anterior
válida configurada: un validador que solo se relaja es un validador que dejó de chequear.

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
