# Delta for frontend-auth

| Field | Value |
|---|---|
| Capability | `frontend-auth` |
| Base spec | `openspec/changes/bloque-6-frontend/specs/frontend-auth/spec.md` |
| Change | `sources-debt-paydown` |
| Design ref | `design.md` — D1, D2, D3, D4 |

## MODIFIED Requirements

### Requirement: api-client-adjunta-bearer-y-maneja-errores-http

`lib/api/client.ts` MUST ser el UNICO modulo que hace `fetch` al backend.
MUST leer `authStore.accessToken` (via el store de Zustand, NO via prop ni parametro)
y adjuntar el header `Authorization: Bearer <token>` a cada request saliente.
MUST prepender `process.env.NEXT_PUBLIC_API_URL` a cada path relativo.
MUST parsear respuestas de error con `Content-Type: application/problem+json`
(RFC 7807) y lanzar un `ApiError` con `{ status: number, detail: string, type: string }`.
Ante HTTP 401: MUST llamar `authStore.clear()` y luego intentar `silentRenew()`;
si `silentRenew` falla, MUST redirigir a `/login`. MUST NOT redirigir ante 403;
MUST lanzar `ApiError` con `status: 403` para que la capa de UI muestre un toast.
Ningun componente MUST importar `client.ts` directamente. Ningun hook MUST leer
`accessToken` directamente del store — `client.ts` lo toma solo.

Además, cada request MUST estar acotado por un límite de tiempo. Si el servidor
no responde antes de ese límite, el cliente MUST reportar la condición como un
tiempo agotado — distinguible, de forma estructural (no por texto libre), de
cualquier rechazo efectivo del servidor. MUST NOT sintetizar un código de estado
HTTP que nunca existió para esa condición. Si la request dispara un reintento
interno (p. ej. tras un 401), ese reintento MUST consumir el tiempo restante del
límite original, no uno nuevo — el límite total percibido por quien llama nunca
se duplica en silencio.

(Previously: ninguna request tenía límite de tiempo; una request colgada
esperaba indefinidamente, sin producir jamás un error observable. Ver design.md D1-D4.)

#### Scenario: client adjunta Authorization Bearer en cada request

- GIVEN `authStore` con `accessToken: 'my-token'`
- WHEN se hace una request vía `apiClient`
- THEN el `fetch` subyacente incluye `Authorization: Bearer my-token`

#### Scenario: client lanza ApiError con status 403 sin redirigir

- GIVEN una respuesta 403 en `application/problem+json`
- WHEN se hace la request
- THEN se lanza `ApiError` con `status: 403` y no hay redirección

#### Scenario: client llama clear y silentRenew ante 401

- GIVEN una respuesta 401
- WHEN se hace la request
- THEN `authStore.clear()` y `silentRenew()` son invocados

#### Scenario: client no adjunta Bearer si el token es null

- GIVEN `authStore.accessToken: null`
- WHEN se hace la request
- THEN el `fetch` no incluye el header `Authorization`

#### Scenario: una request que excede su límite de tiempo se reporta como tiempo agotado, no como rechazo del servidor

- GIVEN una request cuyo servidor nunca responde
- WHEN transcurre el límite de tiempo de esa llamada
- THEN el llamador recibe una condición de tiempo agotado identificable sin parsear texto de error, y nunca un `status` HTTP sintético

#### Scenario: un reintento interno tras un 401 no reinicia el límite de tiempo

- GIVEN una request que dispara el reintento interno de renovación de sesión
- WHEN el reintento también tarda en resolver
- THEN el tiempo agotado se reporta a más tardar cuando vence el límite original de la request, nunca el doble
