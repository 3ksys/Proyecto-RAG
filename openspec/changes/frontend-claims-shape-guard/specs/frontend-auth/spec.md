# Delta for frontend-auth

**Change**: `frontend-claims-shape-guard` — carril Chico (sin migración, sin capability
nueva, sin auth nuevo): spec delta directo, sin proposal ni design.

**Idioma**: español neutro, como `openspec/specs/frontend-auth/spec.md`. Solo esta
capability declara el contrato de `Claims.project_ids`; `frontend-app-shell` y
`chat-query` ya asumen `string[]` en sus propios requirements y no necesitan delta.

## MODIFIED Requirements

### Requirement: jwt-decodificado-a-claims

`authStore.setSession(token)` MUST decodificar el JWT sin verificar firma
(la verificacion la hizo `oidc-client-ts` via JWKS antes de retornar el token)
usando `jwt-decode` (o equivalente). MUST mapear el payload a la interfaz `Claims`
definida en `types/api.ts` con los campos exactos del backend frozen:
`sub: string`, `org_id: string`, `project_ids: string[]`, `roles: Record<string, string>`,
`jti: string`, `exp: number`. MUST almacenar las `claims` en el store
(`authStore.claims`). Si el JWT no contiene alguno de los campos obligatorios
(`sub`, `org_id`, `project_ids`, `jti`, `exp`), MUST llamar `authStore.clear()`
y NO marcar `status: 'authed'`. MUST NOT usar `any` en el tipo de retorno del decode.

`project_ids` MUST además validarse por FORMA en este mismo límite, no solo por
presencia — nunca vía un cast (`decoded.project_ids as string[]` es compile-time only y
deja pasar cualquier forma). Si el valor decodificado es un string no vacío, `setSession`
MUST envolverlo en un array de un elemento — mismo criterio que `_parse_project_ids` del
backend (`oidc_adapter.py:353-366`): un claim de un solo valor puede serializar como
escalar, y rechazarlo penalizaría a un usuario legítimo de un solo proyecto. Si el valor
no es ni string ni array de strings, `setSession` MUST rechazar el token por el mismo
camino estructurado que `missing_claims`, sin marcar `status: 'authed'`.

Este chequeo MUST vivir únicamente en este límite — nunca como guard agregado en un
consumidor — porque cerrar solo el síntoma más ruidoso deja vivo el otro:

| Síntoma | Sitio verificado | Efecto sin este guard |
|---|---|---|
| Crash | `useCan.ts:99` (`canDoAnywhere`, `.some`) — vía `AppSidebarClient.tsx:75`→`modules.ts:76`, montado en TODA ruta autenticada | `TypeError`: cae el shell completo |
| Crash | `roleLabel.ts:65-67` (`.filter`/`.map`) | `TypeError` |
| Crash | `ProjectSelector.tsx:48` (`.map`) | `TypeError` |
| Silencioso | `useCan.ts:56`, `roleLabel.ts:56` (`.includes`) | Substring, no membresía — permiso o rol incorrecto, SIN crash |
| Silencioso | `chat/page.tsx:57,67`, `chat/[conversationId]/page.tsx:53,63` (`projectIds[0]`) | `project_id` de 1 carácter, persistido en `sessionStorage` y enviado al backend |

(Previously: `project_ids: decoded.project_ids as string[]` era un cast sin validar
forma; cualquier valor pasaba. Este bloque agrega la normalización/rechazo de arriba;
las 2 scenarios base se conservan.)

#### Scenario: setSession decodifica el token y popula claims

- **GIVEN** un JWT firmado con payload
  `{ sub: 'u-1', org_id: 'org-1', project_ids: ['p-1', 'p-2'], roles: { 'p-1': 'analyst', 'p-2': 'viewer' }, jti: 'jti-xyz', exp: 9999999999 }`
- **WHEN** `authStore.setSession(jwtString)`
- **THEN** `authStore.claims` contiene exactamente esos campos
- **AND** `authStore.status` es `'authed'`
- _Verificacion vitest:_ `test_set_session_decodes_jwt_to_claims`

#### Scenario: setSession llama clear si el JWT carece de org_id

- **GIVEN** un JWT cuyo payload NO contiene `org_id`
- **AND** `authStore.clear` espiado
- **WHEN** `authStore.setSession(malformedJwt)`
- **THEN** `authStore.clear` es llamado
- **AND** `authStore.status` NO es `'authed'`
- _Verificacion vitest:_ `test_set_session_clears_on_missing_org_id`

#### Scenario: project_ids como string único se normaliza a un array de un elemento

- **GIVEN** un JWT válido salvo `project_ids: 'proj-1'` (string, no array)
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.claims.project_ids` es `['proj-1']`
- **AND** `authStore.status` es `'authed'`
- **AND** `useCan`, `canDoAnywhere`, `roleLabel` y `ProjectSelector` operan sobre un array
  real: ni lanzan `TypeError` ni hacen matching por substring vía `.includes`
- _Verificacion vitest:_ `test_project_ids_single_string_normalized_to_array`

#### Scenario: project_ids con forma inesperada rechaza el token

- **GIVEN** un JWT válido salvo `project_ids: 42` (ni string ni array de strings)
- **AND** `authStore.clear` espiado
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `setSession` DEBE devolver `{ ok: false, reason: 'malformed_token' }`
- **AND** `authStore.clear` es llamado
- **AND** `authStore.status` NO es `'authed'`
- _Verificacion vitest:_ `test_project_ids_invalid_shape_rejects_token`

La razon devuelta es parte del contrato observable, no un detalle interno: `oidc.ts`
rutea `malformed_token` a `invalid_token` ("reintentar puede funcionar") y
`missing_claims` a `no_access` ("un operador tiene que corregir tus atributos"). Un
escenario que solo exigiera que `clear` fuera llamado no podria fallar ante una
regresion que reclasificara la razon, y cada usuario afectado veria el mensaje
equivocado.

#### Scenario: project_ids como array con elementos no-string rechaza el token

La regla normativa exige un array cuyos elementos sean TODOS strings, y un array de
elementos no-string es una clase de entrada DISTINTA de "no es un array": pasa un
`Array.isArray` y falla igual. Sin escenario propio la regla queda cubierta solo en
prosa, y ningun test podria fallar por ella.

- **GIVEN** un JWT verificado cuyo `project_ids` es `[1, 2]`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** la sesion se rechaza por la misma via estructurada que una forma inesperada
- **AND** `setSession` DEBE devolver `{ ok: false, reason: 'malformed_token' }`
- **AND** `claims` NO queda populado, asi que ningun consumidor recibe elementos que
  rompan la comparacion por identidad de `.includes` ni produzcan un `project_id`
  no-string aguas abajo
- _Verificacion vitest:_ `test_project_ids_array_with_non_string_elements_rejects_token`

#### Scenario: project_ids como array con un elemento en blanco rechaza el token completo

Un array puede pasar `Array.isArray` y tener todos sus elementos de tipo string y aun
asi contener uno vacio o de solo espacios. Es una clase de entrada TERCERA, distinta de
"no es array" y de "elementos no-string": la guarda de presencia tampoco la atrapa,
porque para arrays solo evalua `length === 0`. La regla DEBE aplicar la misma exigencia
por valor en la rama escalar y en la rama de array; una rama mas permisiva que la otra,
dentro de la funcion cuyo unico trabajo es cerrar una brecha de forma, es la brecha.

Un elemento en blanco no es cosmetico: `chat/page.tsx` autoselecciona `projectIds[0]`,
asi que un blanco a la cabeza se vuelve el `project_id` activo, se persiste, y toda
consulta posterior recibe 403 — una sesion que se auto-bloquea, construida desde un
token que el backend habria rechazado de plano (valida cada elemento como UUID canonico
en `oidc_adapter.py`).

- **GIVEN** un JWT verificado cuyo `project_ids` es `['proj-1', '   ']`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `setSession` DEBE devolver `{ ok: false, reason: 'malformed_token' }`
- **AND** el claim se rechaza COMPLETO: un elemento invalido detras de uno valido NO se
  tolera ni se filtra
- **AND** `claims` queda en `null`
- _Verificacion vitest:_ `test_project_ids_array_with_blank_string_element_rejects_token`

#### Scenario: project_ids escalar en blanco pertenece a la guarda de presencia

Frontera explicita entre las dos guardas, porque no esta donde parece. Un valor escalar
en blanco NUNCA llega a la guarda de forma: `isClaimAbsent` corre primero y para un
string evalua `trim() === ''`, de modo que `'   '` es un claim AUSENTE. La razon
resultante es `missing_claims`, y es la mejor de las dos: un atributo del IdP con solo
espacios es precisamente algo que un operador debe corregir, no algo que el usuario
pueda resolver reintentando.

- **GIVEN** un JWT verificado cuyo `project_ids` es `'   '`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `setSession` DEBE devolver
  `{ ok: false, reason: 'missing_claims', missing: ['project_ids'] }`
- **AND** `authStore.status` NO es `'authed'`
- _Verificacion vitest:_ `test_project_ids_blank_scalar_is_owned_by_the_presence_guard`
