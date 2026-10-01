# Delta for frontend-auth

Base: `openspec/specs/frontend-auth/spec.md`. Cambio: `rebrand-tekiio-ui`. Frame Figma `906:21520`;
medidas en `openspec/changes/rebrand-tekiio-ui/exploration.md` ("Login").

Decisión del usuario (2026-09-30): el login conserva **solo** el ingreso con Google. Del frame se
toma el estilo, no los controles de email/contraseña. El flujo OIDC/PKCE (`oidc-login-redirecta-al-idp`)
y la copy normada por `copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1` no cambian, así
que ningún requirement existente se modifica.

- **ADDED** `login-contrato-visual-del-rebrand-solo-google`.

## ADDED Requirements

### Requirement: login-contrato-visual-del-rebrand-solo-google

`app/(auth)/login/page.tsx` MUST renderizar una card de 611px de ancho sobre Surface, radio 20,
con el wordmark a 105×30, el título en `headline-lg` display, el subtítulo en `title-lg` display
regular color Outline, un divisor, el botón de Google y el pie
`Acceso restringido - solo personal Tekiio` (14 Medium, Outline) precedido por un ícono de candado.
El halo de fondo MUST ser un círculo centrado del rol Secondary al 50% de opacidad con desenfoque, y
MUST reemplazar al halo `bg-cta/10`; MUST expresarse con un token, no con el literal `#a8bebb`. El
botón MUST ocupar el ancho de la card, con fondo del rol Secondary, texto On Secondary 16 Medium,
radio 8 e ícono leading, y su texto MUST seguir saliendo de `auth.loginWith` (nombra a Google).
La página MUST NOT renderizar campos de email ni contraseña, ni "Mantener sesión", ni "¿Olvidaste
tu contraseña?". Los mensajes de error de acceso existentes MUST seguir renderizándose en la card.

#### Scenario: el login ofrece solo el ingreso con Google

- **GIVEN** la página de login sin sesión
- **WHEN** renderiza
- **THEN** existe un único botón de ingreso, cuyo nombre accesible contiene "Google"
- **AND** no existe ningún `input` de tipo `email` o `password`, ni los textos "Mantener sesión" u
  "¿Olvidaste tu contraseña?"
- _Verificación vitest:_ `test_login_renders_only_the_google_sign_in_button` — **a crear**

#### Scenario: el botón conserva el flujo OIDC existente

- **GIVEN** la página de login
- **WHEN** se activa el botón de Google
- **THEN** se invoca el mismo inicio de login OIDC que antes del rebrand, sin parámetros nuevos
- _Verificación vitest:_ `test_login_button_still_starts_the_oidc_flow` — **a crear** (o el test
  existente de `oidc-login-redirecta-al-idp`, si ya cubre el click)

#### Scenario: el botón usa el par Secondary y el halo no usa literales

- **GIVEN** `login/page.tsx`
- **WHEN** se inspeccionan las clases del botón y del halo
- **THEN** el botón lleva `bg-accent`/`text-accent-foreground` (rol Secondary), el halo usa el token
  Secondary con opacidad, y el archivo no contiene `bg-cta/10` ni `#a8bebb`
- _Verificación vitest:_ `test_login_button_and_glow_use_secondary_tokens` — **a crear**

#### Scenario: el pie de acceso restringido se renderiza verbatim

- **GIVEN** la página de login
- **WHEN** renderiza
- **THEN** aparece el texto exacto `Acceso restringido - solo personal Tekiio`
- _Verificación vitest:_ `test_login_footer_renders_restricted_access_copy` — **a crear**

#### Scenario: un error de acceso sigue visible con el nuevo layout

- **GIVEN** la página de login con un error `no_project_access` en la sesión
- **WHEN** renderiza
- **THEN** el mensaje `errorNoProjectAccess` aparece dentro de la card
- _Verificación vitest:_ `test_login_still_renders_access_error_inside_card` — **a crear**
