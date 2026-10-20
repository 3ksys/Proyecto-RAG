# Delta for frontend-e2e

Base: `openspec/specs/frontend-e2e/spec.md`. La propuesta no listaba esta capacidad: el grep de
normativa sobre `POST /query` encontró que el suite E2E fija la request de consulta del browser por
su ruta (`page.route('**/query', …)`). Con el streaming activo el browser pregunta por
`POST /query/stream`, y un glob `**/query` no lo intercepta: el escenario del header `Authorization`
quedaría sin request que observar. El mock completo de `/query/stream` lo fija
`chat-query §e2e-mock-backend-stubs-conversation-routes` (delta de este cambio).

## MODIFIED Requirements

### Requirement: boundary-arquitectonico-verificado-en-e2e

Los tests E2E MUST verificar indirectamente que la frontera arquitectonica del design §0 no
fue rota: el cliente HTTP del browser (TanStack Query hooks + la capa `lib/api`) MUST
enviar el header `Authorization: Bearer <token>` en la request de consulta —`POST /query/stream`
con el streaming activo, `POST /query` sin él—. El test
MUST interceptar **los dos** endpoints con `page.route()` o `page.on('request', ...)` de Playwright,
MUST aseverar que al menos una request de consulta fue observada (para no ser verde por vacuidad) y
verificar la presencia del header en ella. MUST NOT verificar el valor del token (es un detalle
interno del `authStore`), solo que el header existe y tiene el formato `Bearer <algo>`.
Este requirement NO testea la logica interna del componente — testea el comportamiento
observable del browser en el flujo completo.
(Previously: el header se exigía "en los requests a `POST /query`" y el interceptor era
`page.route('**/query', ...)`, que no ve `/query/stream`.)

#### Scenario: la request de consulta incluye el header Authorization Bearer en el browser

- **GIVEN** `auth.loginAs('analyst', 'proj-1')` ejecutado
- **AND** interceptores Playwright sobre `**/query` y `**/query/stream` que capturan los headers del request
- **WHEN** el analyst envia una pregunta en el `ChatComposer`
- **THEN** se observó exactamente una request de consulta
- **AND** tiene el header `Authorization` con valor que empieza por `"Bearer "`
- **AND** el valor no es `"Bearer null"` ni `"Bearer undefined"`
- _Verificacion playwright:_ `post_query_envia_authorization_bearer` — test EXISTENTE, **cuerpo modificado** (intercepta los dos endpoints y asevera que hubo request)

## ADDED Requirements

### Requirement: en-e2e-el-backend-de-test-responde-la-consulta-por-json-y-por-stream

Donde un requirement o escenario vigente de esta capacidad dice que "el backend de test responde a
`POST /query` con X", o intercepta el body de `POST /query`, MUST leerse como la request de consulta
que el browser emita: el mock MUST servir el mismo `QueryResponse` X como cuerpo JSON en `**/query` y
como `data` del evento `final` en `**/query/stream`, y una aserción sobre el body MUST aplicarse a la
request que efectivamente se emitió. Los E2E MUST correr con el streaming activo (la configuración
por defecto) para ejercer el camino real.

#### Scenario: el flujo del analyst renderiza la respuesta llegada por stream

- **GIVEN** el mock de la configuración por defecto (streaming activo)
- **WHEN** el analyst pregunta "que es un acorde?"
- **THEN** la request emitida es `POST /query/stream` y el `ChatPanel` muestra el `answer`, las fuentes y la confianza del fixture
- _Verificacion playwright:_ `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence` — test EXISTENTE, **cuerpo modificado** (asevera el endpoint emitido)
