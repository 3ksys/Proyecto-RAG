# Delta para frontend-auth

> El nombre del requirement se conserva verbatim (`auth-callback-intercambia-code-por-token`)
> como identificador estable heredado de `openspec/specs/frontend-auth/spec.md`.
> La prosa del requirement de abajo está redactada en español, igual que la spec base de
> esta capability, de modo que el merge al archivar no produzca un documento híbrido.

## MODIFIED Requirements

### Requirement: auth-callback-intercambia-code-por-token

`app/auth/callback/page.tsx` MUST invocar `lib/auth/oidc.handleCallback()` al
montarse. `handleCallback()` MUST llamar `UserManager.signinRedirectCallback()`
para intercambiar el `code` por el `access_token` usando el `code_verifier` PKCE
almacenado en `sessionStorage` por `oidc-client-ts`. MUST extraer el
`access_token` del `User` retornado y llamar
`authStore.setSession(token)`. Una vez completado el intercambio, MUST redirigir
al usuario a `/` (la pantalla de inicio) usando `router.push('/')`
(Next.js App Router) — no a `/chat`. MUST NOT exponer el `access_token` en
la URL ni en `localStorage`. Si `signinRedirectCallback` lanza, MUST
limpiar el store (`authStore.clear()`) y redirigir a
`/login?error=callback_failed`.

(Previously: redirigía a `/chat` via `router.push('/chat')`. Cambiado
porque `figma-shell-home-migration` convierte `/` en la pantalla de aterrizaje
con el lanzador de módulos; el flujo de entrada principal debe aterrizar ahí, no
a mitad del flujo de trabajo en el chat.)

#### Scenario: handleCallback extrae el token y llama setSession

- GIVEN `UserManager.signinRedirectCallback` mockeado para resolver con
  `{ access_token: 'tok-abc123', profile: { sub: 'u1' } }`
- AND `authStore.setSession` espiado
- WHEN `await handleCallback()`
- THEN `authStore.setSession` es llamado con `'tok-abc123'`
- _Verificacion vitest:_ `test_handle_callback_calls_set_session_with_access_token`

#### Scenario: handleCallback redirige a / tras exito

- GIVEN un callback exitoso (`signinRedirectCallback` resuelve)
- AND `router.push` espiado
- WHEN `await handleCallback()`
- THEN `router.push` es llamado con `'/'`
- _Verificacion vitest:_ `test_handle_callback_redirects_to_home_on_success`

#### Scenario: handleCallback limpia el store y redirige a /login en error

- GIVEN `UserManager.signinRedirectCallback` mockeado para rechazar con
  `new Error('invalid_grant')`
- AND `authStore.clear` espiado
- WHEN `await handleCallback()`
- THEN `authStore.clear` es llamado
- AND `router.push` es llamado con `'/login?error=callback_failed'`
- _Verificacion vitest:_ `test_handle_callback_clears_store_and_redirects_on_error`
