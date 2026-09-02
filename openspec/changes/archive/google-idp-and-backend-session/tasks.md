# Tasks — Google como IdP y sesión emitida por el backend

Batches por clúster de dependencias, techo ~250k tokens y piso ~4 unidades por batch (medido:
batchear sale 2,14× más barato por unidad). **Checkpoint del orquestador entre batches** — es lo que
atrapó tres errores de planificación en ciclos anteriores.

Orden obligatorio: B1 → B2 → B3 → B4. B1 y B2 son backend y se despliegan antes que B3 (frontend);
un frontend nuevo contra un backend viejo manda un token que el middleware no sabe validar.

Strict TDD activo: test rojo antes de implementación en cada unidad.

---

## B1 — Token de sesión propio (backend) — **COMPLETO**, commit `a57a91b`

**CORRECCIÓN DE PLANIFICACIÓN, hecha en el checkpoint entre unidades.** La versión original de
este batch decía que se podía desplegar solo «porque el middleware acepta el token propio y
todavía nadie lo emite». **Es falso.** Design D6 exige UN solo validador, y
`api/middleware/auth.py` alimenta `IdentityResolverPort.resolve(email=...)` desde el claim
`email` del id_token de Google, que el token propio no lleva. Cablearlo en B1 habría resuelto
cada request contra un email vacío: 401 a todo el mundo. **El adapter se embarca SIN CABLEAR** y
el swap es atómico con el endpoint de intercambio (B2). Las unidades 1.3 y 1.4 de la versión
original describían trabajo que el middleware YA HACE, así que se retiran de acá.

- [x] **1.1** `SessionTokenIssuerPort` + `RS256SessionTokenAdapter`: firma y verifica RS256 con `iss`/`aud`/`sub`/`jti`/`iat`/`exp` y nada más (design D4). Tolerancia de clock skew explícita, y un test que prueba que ese valor CAMBIA un resultado.
- [x] **1.2** `settings.py`: cinco campos, validador que rechaza al arranque la configuración PARCIAL (clave sin par, claves sin `iss`/`aud`, PEM sin forma) y cota superior del TTL contra la confusión segundos/milisegundos.
- [x] **1.3** De-duplicación: el forjador del token de algorithm-confusion sube a `conftest` y los tres call sites del test del OIDC se migran, en vez de dejar dos copias verbatim de un helper de seguridad.
- [x] **1.4** Mutación sobre la frontera de seguridad: **14/14 muertas**, re-corridas después de `ruff format`. La primera pasada tuvo 6 sobrevivientes con 18 tests verdes — dos huecos reales de test (el ORDEN de la allowlist de algoritmos; `iss`/`aud` faltantes del test de claim ausente), un hallazgo de librería (`verify_exp`/`verify_iss`/`verify_aud` son INERTES en python-jose 3.5.0 mientras el `require_*` esté activo) y un mutante equivalente (con `issuer=` pasado a `decode`, un `iss` ausente se rechaza sin importar `require_iss`).
- [x] **1.5** Gates: `ruff check`, `ruff format --check`, `mypy`, `lint-imports` limpios; suite completa 1857 passed / 1 skipped / exit 0 con Docker arriba y `KB_REQUIRE_INTEGRATION=1`.

**MOVIDO A B2:** `resolve_by_user_id`. Era la única unidad que quedaba de B1, y una unidad sola
está por debajo del piso de ~4 que este repo midió como 2,14× más barato por unidad. Además B2 la
necesita en el mismo clúster de dependencias: el endpoint resuelve por email una vez en el login,
el middleware por `user_id` en cada request.

## B2 — Intercambio de código con Google + resolución por id + CABLEADO — **COMPLETO**

Dos decisiones nuevas salieron de escribir este batch y quedaron en `design.md`:

- **D10**, del checkpoint entre clústeres: el endpoint de intercambio es AGNÓSTICO del
  IdP, porque hardcodear Google dejaba el dev local con Keycloak sin camino y forzaba
  dos validadores según el entorno.
- **D11**, de escribir el router: dónde SÍ se puede distinguir la causa de un rechazo.
  La primera versión de esa decisión era más complicada y no más segura — se revisó al
  implementarla, porque `IdentityResolutionError` solo es alcanzable DESPUÉS de un token
  válido, así que el handler único es correcto y no hace falta un caso especial por ruta.

Y una PENDIENTE detectada: `NEXT_PUBLIC_DEV_AUTOLOGIN` (password grant contra Keycloak)
es INCOMPATIBLE con el modo sesión del backend. **Corregido por el 4R (RESIL-004): acá
decía que la falla es "ruidosa (401 inmediato)". Era falso** — el gate retorna `false`
antes de cualquier request, así que no había 401 ni log ni error: cero señal. Ahora emite
un `console.warn`. Declarado en el runbook de B4.

Este batch es el que vuelve real el token propio: hasta que se cablee, `RS256SessionTokenAdapter`
es código muerto a propósito. El cableado MUST ser atómico con 2.8 y 2.9 — un composition root
que emita el token propio mientras el middleware resuelve por email da 401 a todos.

- [x] **2.8** `IdentityResolverPort`: resolución por **id de usuario de la app**, misma
  `ResolvedIdentity`, mismos rechazos (`inactive`, id inexistente, `iat` viejo, `iat` ausente).
  **MUST NOT escribir** — la activación de `pending` pertenece al login, que es el único momento
  con `email` e `idp_subject` verificados. Efecto colateral bueno: hoy `resolve()` puede hacer un
  write en CADA request; con esto, una sola vez por login.
- [x] **2.9** Reusar la MISMA lógica de grants efectivos que la resolución por email. Duplicarla
  dejaría los dos caminos divergiendo en permisos, que es la clase de defecto que nadie ve hasta
  que alguien accede a algo que no le corresponde. Test explícito de equivalencia entre ambos.
- [x] **2.10** Cablear el composition root: `AuthPort` pasa a ser el validador del token propio.
  El validador del IdP queda encerrado en el endpoint de intercambio. **Una sola forma de
  token** (design D6), con el test que exige que un id_token del IdP válido sea RECHAZADO por
  el middleware — sin ese test la mitigación está escrita, no verificada.
- [x] **2.11** **El CUERPO del middleware también cambia**, no solo el cableado (detectado en el
  checkpoint, faltaba en esta lista): `get_current_claims` hoy hace
  `resolve(email=token_claims.raw["email"])` y pasa a `resolve_by_user_id(user_id=claims.sub,
  iat=...)`. El token propio no lleva email, así que dejar el cuerpo como está resolvería cada
  request contra un email vacío.
- [x] **2.1** Adapter de intercambio de código, **agnóstico del IdP** (design D10): POST
  server-side con `client_secret`, `code`, `code_verifier`, `redirect_uri`,
  `grant_type=authorization_code`, contra el token endpoint que sale de CONFIGURACIÓN. No
  hardcodea Google, porque hardcodearlo dejaría el dev local con Keycloak sin camino y forzaría
  dos validadores según el entorno — lo que D6 prohíbe.
- [x] **2.2** Router de auth NUEVO (hoy no existe): `POST /auth/session` recibe `{code, code_verifier}` → intercambia → valida el id_token con `OIDCAuthAdapter` (firma, `aud`, `hd=tekiio.com.ar`, `exp`) → resuelve el usuario por `idp_subject` → emite el token propio.
- [x] **2.3** `settings.py`: `GOOGLE_OAUTH_CLIENT_ID` y `GOOGLE_OAUTH_CLIENT_SECRET`.
- [x] **2.4** Caminos de denegación DISTINGUIBLES, mapeados a los cuatro códigos que el frontend ya sabe mostrar (`inactive_account`, `no_project_access`, `access_check_failed`, `invalid_token`). Un error genérico acá reintroduce la pantalla muda que este diseño ya arregló una vez.
- [x] **2.5** El error de Google NO se filtra crudo al cliente: `client_secret is missing` o similar es información de configuración nuestra. Log completo, respuesta genérica.
- [x] **2.6** Tests unitarios + integración con un token endpoint de Google falso: éxito, `hd` ajeno, `aud` ajeno, código ya usado, timeout de Google, usuario inexistente, usuario `inactive`.
- [x] **2.7** Mutación sobre el endpoint: es frontera de seguridad. En particular mutar la validación de `hd` y la de `aud`.

## B3 — Frontend — **COMPLETO**

**B3 NO ES DESPLEGABLE SOLO.** El frontend postea a `POST /auth/session`, que no puede
emitir token hasta que existan las claves de firma — o sea B4. B3 y B4 son **un solo
despliegue**, y por eso la copy que nombra Google entra acá y no espera.

**Unidad 3.4 resultó ser CERO trabajo, y eso es un hallazgo:** `authStore.setSession` ya
decodifica solo `sub`/`jti`/`exp` y resuelve permisos por `GET /me`, que es exactamente lo
que el token propio lleva. El diseño previo pagó por adelantado esta factura también.

**El grep transversal (3.7) encontró lo que el typecheck NO ve:** dos archivos de test
mockeando `silentRenew` —una función que ya no existe, así que el mock deja al test
asertando contra un fantasma— y tres comentarios describiéndola como código vivo. Un
`vi.mock` con una clave extra typechequea perfecto, y un comentario colgado también.

- [x] **3.1** `login()`: armar la URL de autorización con PKCE S256 propio, `state`, y el `code_verifier` en `sessionStorage` (NUNCA `localStorage`, riesgo R6).
- [x] **3.2** `handleCallback`: validar `state`, postear `{code, code_verifier}` a `/auth/session`, guardar el token propio en `authStore`. Ya no usa `signinRedirectCallback()`.
- [x] **3.3** Retirar `silentRenew` y arreglar sus TRES call sites: `providers.tsx` (dos) y `client.ts` en el retry de 401 (design D8). Un 401 pasa a mandar al login. **Cambio de comportamiento observable** — necesita test propio, no solo compilar.
- [x] **3.4** `authStore.setSession` sobre el token propio: ya resuelve permisos por `GET /me`, así que el cambio es de forma de token, no de flujo.
- [x] **3.5** Copy `loginWith` → Google en los dos locales, y **tensar** `login-copy.test.ts` para EXIGIR que nombre Google. Su docstring ya dice que ese momento es cuando los cinco valores se voltean. Satisface el MUST pendiente `copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1`.
- [x] **3.6** Tests: callback exitoso, `state` que no coincide, `/auth/session` devolviendo cada uno de los cuatro códigos, 401 llevando al login sin intentar renovar.
- [x] **3.7** Grepear `silentRenew` y `signinRedirectCallback` en todo `tests/` antes de dar por hecho el batch: un set dirigido es ciego justo donde está el cambio, y saltear eso ya costó 18 tests rotos en un commit reportado como verde.

## B4 — Config, secrets y despliegue — **COMPLETO EN LO QUE DEPENDE DEL REPO**

Tres unidades NO se pueden cerrar desde acá y quedan explícitas en vez de marcadas:

- **4.1 a medias**: el `ExternalSecret` está escrito y apunta a dos secrets de Secrets
  Manager que **NO EXISTEN todavía** (`mobeats-kb/dev/google-oauth`,
  `mobeats-kb/dev/session-token`). Crearlos requiere acceso a AWS. El runbook trae el
  `openssl` exacto para el par RS256.
- **4.5 es del usuario**: el pedido a infra existe solo como PDF, sin fuente en este repo,
  así que la línea falsa («Ningún client secret») no se puede corregir desde acá. El
  runbook la cita textual con la contradicción explicada.
- **4.6 bloqueada**: la verificación end-to-end necesita confirmado el paso 4 del pedido
  (que el admin de Workspace marcó el Client ID como confiable). Si sigue bloqueado, el
  login falla y el motivo aparece solo en el log del api.

Lo que SÍ se cerró: los cinco valores del chart, su cableado a variables de entorno —sin
eso los valores son inertes—, los dos build args del CI en el MISMO commit, y el runbook
con orden de despliegue, tabla de diagnóstico y rollback.

- [~] **4.1** `mobeats-kb/dev/google-oauth` en Secrets Manager (client secret) y la clave de firma; extender `infra/secrets/40-external-secret-app.yaml`.
- [x] **4.2** `charts/mobeats-kb/values-dev.yaml`: los cuatro valores al trío de Google + `googleWorkspaceHd: "tekiio.com.ar"`. **Borrar** el candidato `mobeats.io` anotado, que es incorrecto.
- [x] **4.3** `.gitlab/ci/build.yml`: `NEXT_PUBLIC_OIDC_ISSUER` a `https://accounts.google.com`, `NEXT_PUBLIC_OIDC_CLIENT_ID` desde variable de CI, redirect ya correcto. **Todo en el mismo commit que 4.2.**
- [x] **4.4** Runbook de despliegue con el ORDEN (backend antes que frontend) y el rollback por config a Cognito.
- [~] **4.5** Corregir el pedido a infraestructura: la línea «Ningún client secret» es falsa y ese documento ya circuló. Necesario antes de pedir el client de producción.
- [~] **4.6** Verificar el login real end-to-end en dev con una cuenta `@tekiio.com.ar`. Confirmar además el **paso 4** del pedido (Workspace marcó el Client ID como confiable) — si está bloqueado el síntoma es un error de login sin causa aparente.

## Gates del ciclo

- [ ] Docker arriba ANTES de cualquier fase que toque persistencia (`docker version`, nunca los puertos). Sin daemon, los tests de integración se auto-saltean y la suite reporta éxito igual.
- [ ] Suite completa UNA vez **por CICLO, no por batch**. Medido en B1: 46 min (2770 s), la MITAD
  del wall clock del batch entero. Correrla en B2, B3 y B4 serían ~2,3 h de gate repetido. Dentro
  de cada batch va solo dirigido, incluyendo siempre los guards transversales. La completa se
  corre antes de cerrar el ciclo, que es lo que CI va a correr igual. **Excepción ya usada:** B1
  se commiteó solo, así que se corrió entera ahí.
- [ ] `ruff check`, `ruff format --check`, mypy, import-linter, `npm run lint`, `npm run typecheck` — leídos del CI y corridos verbatim.
- [ ] Mutación AL FINAL, contra el código que se embarca: si un gate obliga a tocar código después, la evidencia de mutación caduca.
- [ ] `task ci:validate` antes de push.
- [ ] **4R completo** (carril Grande, y además auth/permisos): `review-risk`, `review-reliability`, `review-resilience`, `review-readability`.
- [ ] Antes de `review-start`: árbol sin modificaciones ajenas (hay un `.claude/settings.local.json` pendiente), y `--intended-untracked-manifest` con los archivos nuevos — sin ese flag el target los omite en silencio y el receipt miente.
- [ ] Fila de métricas por checkpoint, con modelo y `effort`, escrita por el orquestador desde la notificación del agente. Sin medición, la fila va sin número y se dice por qué.

## Deuda declarada, fuera de alcance

- Rotación de la clave de firma (design D3).
- Retiro de oidc-client-ts, que para Google solo aporta el logout de Keycloak local (design D9).
- `openspec/config.yaml` dice «Cognito + Redis blacklist»; PRD :75 y :117 divergen. Editar DESPUÉS de `review-start`.
- Sesión persistente entre días (BFF con cookies) si el re-login a las 8 h molesta en la práctica.


---

## Leyenda de estados

- `[x]` cerrado y verificado.
- `[~]` **no cerrable desde el repo**: necesita acceso a AWS, a la consola de GCP, o una
  confirmación de infraestructura. Marcado así en vez de `[x]` a propósito — un checklist
  que dice hecho lo que no lo está es peor que uno incompleto.
