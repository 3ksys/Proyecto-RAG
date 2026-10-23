# Delta for identity-provisioning

Base: `openspec/specs/identity-provisioning/spec.md`. Carril **Grande**. Fuentes: `design.md` D2 (manda
sobre el proposal: C1, el piso de la desactivación es `revocation_floor()` y no `now()`).

**Qué cambia.** La desactivación deja de ser solo SQL: tiene ruta
(`api-endpoints §put-users-deactivation-desactiva-y-reactiva`). Que un `inactive` no se
re-aprovisione ya es cierto en el código (`resolve()` solo aprovisiona ante usuario desconocido); este
delta lo **fija** con escenarios. Que borrar un `pending` no bloquee el login con self-service es un
comportamiento **declarado**, no un defecto.

`ciclo-de-vida-de-usuario-por-estado-y-busqueda-por-email` y
`aprovisionamiento-self-service-en-el-primer-login` siguen siendo verdaderos sin cambios.
`mobeats-identity-rol-de-lectura-pre-guc` también: las columnas nuevas no se le otorgan
(`user-invitations §el-estado-de-invitacion-vive-en-la-fila-del-usuario`).

## ADDED Requirements

### Requirement: borrar-un-pending-no-bloquea-su-login-con-self-service

Borrar un usuario `pending` (`api-endpoints §delete-users-elimina-solo-un-usuario-pending`) elimina su
fila y nada más. Si el aprovisionamiento self-service está activo, el próximo login de esa persona con
una cuenta del Workspace MUST seguir el camino de un email desconocido: crea una fila `active` **sin
sujeto** (`aprovisionamiento-self-service-en-el-primer-login`). Esto es **deliberado y declarado**: la
forma de impedirle el ingreso es desactivarla, no borrarla. Con self-service apagado, el login MUST
responder 401 como para cualquier email sin fila.

#### Scenario: con self-service, el login posterior al borrado aprovisiona sin sujeto

- **GIVEN** un `pending` con Área y Nivel, borrado por API, y self-service activo
- **WHEN** esa persona inicia sesión con su cuenta del Workspace
- **THEN** existe una fila nueva `active` sin Área, Nivel ni marca de administrador
- _Verificación pytest (integración):_ `test_login_after_deleting_a_pending_user_self_provisions_without_subject` — a crear

#### Scenario: sin self-service, el login posterior al borrado es 401

- **GIVEN** un `pending` borrado por API, y self-service apagado
- **WHEN** esa persona inicia sesión
- **THEN** 401 y ninguna fila nueva
- _Verificación pytest (integración):_ `test_login_after_deleting_a_pending_user_without_self_service_returns_401` — a crear

## MODIFIED Requirements

### Requirement: revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist

Desactivar una persona (`UPDATE users SET status='inactive'`) MUST producir 401 en el próximo
request, sin depender de la vida del token. `UPDATE users SET tokens_valid_from = now()` MUST
invalidar cualquier token con `iat < tokens_valid_from`, incluso si la persona sigue `active`.

**La desactivación tiene ruta.** `PUT /users/{user_id}/deactivation` MUST escribir `status='inactive'`
y, en la misma escritura, subir `tokens_valid_from` al **piso de revocación compartido** (el mismo de
`PUT /users/{user_id}/admin`, calculado con el reloj de la aplicación), nunca a `now()` de la base.

**Un `inactive` no vuelve por el self-service.** Su login MUST responder 401 y MUST NOT crear una fila
nueva, aunque el aprovisionamiento self-service esté activo: la fila existe, así que no es un email
desconocido.

**Reactivar no rehabilita tokens viejos.** La reactivación MUST NOT bajar `tokens_valid_from`: un token
emitido antes de la desactivación MUST seguir rechazado. Reactivar a quien nunca inició sesión MUST
devolverlo a `pending` —`active` sin `idp_subject` viola `users_active_requires_idp_subject`—, y su
primer login lo activa por el camino de siempre (`ciclo-de-vida-de-usuario-por-estado-y-busqueda-por-email`).
(Previously: la desactivación solo era alcanzable por SQL; nada fijaba que un `inactive` no se
re-aprovisiona, ni qué pasa con el piso y con un `pending` al reactivar.)

#### Scenario: desactivar a una persona bloquea su próximo request sin logout

- **GIVEN** un usuario `active` con un token válido y no expirado
- **WHEN** un admin hace `UPDATE users SET status='inactive'` y el usuario reintenta con el mismo
  token
- **THEN** HTTP 401
- _Verificación pytest (integración):_ `test_deactivating_user_blocks_next_request_without_logout`

#### Scenario: tokens_valid_from invalida un token con iat anterior sin desactivar a la persona

- **GIVEN** un usuario `active` con `tokens_valid_from = T`
- **WHEN** llega un token con `iat < T`
- **THEN** HTTP 401
- **AND** un token nuevo con `iat >= T` pasa
- _Verificación pytest (integración):_ `test_tokens_valid_from_invalidates_older_iat_tokens`

#### Scenario: un token SIN `iat` no puede saltear la revocación (fail-closed)

**Actualizado por S2 (`design.md` §5): `oidc_adapter.py` ahora valida con `require_iat: True`** — el
endurecimiento que este mismo escenario anticipaba como "alcance de S2" ya aterrizó (ver
`oidc-jwks-validation`, requirement `require-iat-obligatorio-para-la-revocacion-por-tokens-valid-from`).
Un token sin `iat` MUST ser rechazado ya en la capa de criptografía, antes de llegar al resolver.

Este escenario sigue vivo como **defensa en profundidad, no redundancia decorativa**: prueba el
resolver de forma AISLADA, con un `iat=None` construido a mano (nunca un token real, que el
adaptador ya rechaza antes) — exactamente lo que exige la guarda que sobrevive en
`identity_adapter.py`. Las dos capas son deliberadas: si un refactor futuro relaja `require_iat` en
el adaptador OIDC, esta guarda sigue cerrando la ventana sin que nadie tenga que acordarse de las
dos a la vez.

- **GIVEN** un usuario con `tokens_valid_from` seteado (siempre, por el default de la columna)
- **WHEN** `PostgresIdentityAdapter.resolve` recibe `iat=None` directamente (bypaseando el
  adaptador OIDC, que ya no deja pasar este caso)
- **THEN** `IdentityResolutionError` — MUST rechazarse, no omitir el chequeo
- **AND** esto es defensa en profundidad respecto del `require_iat: True` del adaptador OIDC, no un
  sustituto — las dos capas se mantienen deliberadamente
- _Verificación pytest (unit, fila entregada a mano):_
  `test_missing_iat_is_rejected_when_tokens_valid_from_is_set`

#### Scenario: la desactivación por API rechaza el próximo request por id

- **GIVEN** un usuario `active` con un token que hoy pasa la resolución por id
- **WHEN** un admin lo desactiva por `PUT /users/{user_id}/deactivation`
- **THEN** el próximo request con ese token responde 401
- _Verificación pytest (integración):_ `test_deactivation_endpoint_returns_401_on_the_next_request_by_id` — a crear

#### Scenario: un inactive no se re-aprovisiona con self-service activo

- **GIVEN** un usuario desactivado por API y self-service activo
- **WHEN** esa persona inicia sesión con su cuenta del Workspace
- **THEN** 401 y la cantidad de filas de `users` con su email sigue siendo una, `inactive`
- _Verificación pytest (integración):_ `test_login_of_a_deactivated_user_with_self_service_on_returns_401_without_a_new_row` — a crear

#### Scenario: reactivar a quien nunca entró lo deja pending y su primer login lo activa

- **GIVEN** un `pending` desactivado y después reactivado por API
- **WHEN** inicia sesión por primera vez
- **THEN** antes del login la fila está `pending`; después, `active` con su `idp_subject`
- _Verificación pytest (integración):_ `test_reactivating_a_never_logged_in_user_returns_it_to_pending_and_login_activates_it` — a crear

#### Scenario: un token previo a la desactivación sigue rechazado tras reactivar

- **GIVEN** un `active` con un token emitido antes de desactivarlo
- **WHEN** se lo desactiva, se lo reactiva y reintenta con ese token
- **THEN** 401; un token emitido después de la reactivación pasa
- _Verificación pytest (integración):_ `test_a_token_issued_before_deactivation_stays_rejected_after_reactivation` — a crear
