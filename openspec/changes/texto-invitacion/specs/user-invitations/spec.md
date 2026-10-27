# Delta for user-invitations

Base: `openspec/specs/user-invitations/spec.md`. Carril **Chico** (cambio de copy, sin migración, sin
capability nueva, sin auth/RLS).

**Por qué.** Decisión de producto del 2026-10-27: el texto del correo de invitación cambia y **ya no
nombra a quien dio de alta al usuario**. Consecuencias normativas: (1) asunto y cuerpo nuevos; (2) el
saludo sin nombre pasa de `Hola,` a `Hola:`; (3) se elimina la regla de `{admin}` / `Un administrador`
y la función pura deja de recibir el nombre de quien da de alta; (4) el cuerpo pasa a cuatro párrafos.
`actor_display_name` (la consulta del nombre del actor) tenía como único consumidor este mensaje y se
elimina junto con el parámetro.

El nombre del requirement se conserva (`...-escapa-los-nombres`): renombrarlo obligaría a un REMOVED +
ADDED sin cambio de contrato de escape. Ningún otro spec cita la copia vieja ni el nombre de quien da de
alta (verificado con grep sobre `openspec/specs/`).

## MODIFIED Requirements

### Requirement: el-contenido-de-la-invitacion-es-fijo-y-escapa-los-nombres

El mensaje de invitación MUST construirse por una función pura a partir del destinatario, el nombre
del destinatario y la URL de la aplicación (`frontend_origin` del entorno). Su contenido MUST ser
exactamente el de la decisión de producto del 2026-10-27:

| Parte | Texto |
|---|---|
| Asunto | `Acceso habilitado a la Base de Conocimiento de Tekiio` |
| Cuerpo | cuatro párrafos separados por una línea en blanco: `Hola {nombre}:` · `Te damos la bienvenida a la Base de Conocimiento de Tekiio. Ya podés empezar a usarla.` · `Para ingresar, entrá a {link} con tu cuenta de Google de Tekiio.` · `El equipo de Tekiio` |

- Destinatario sin nombre (vacío o solo espacios) → el saludo MUST ser `Hola:`. Un nombre no vacío
  MUST recortarse de espacios en los extremos.
- `{link}` MUST ser la URL de la aplicación recibida (`frontend_origin`); MUST NOT estar fija en el código.
- El mensaje MUST NOT nombrar a quien dio de alta al usuario: esa información no es entrada de la
  función (decisión de producto del 2026-10-27).
- MUST incluir una versión de texto plano y una HTML mínima (un `<p>` por párrafo, el link como
  `<a href="{link}">{link}</a>`). La HTML MUST NOT referenciar imágenes ni recursos remotos, y **todo**
  valor interpolado en ella (el nombre del destinatario y el `href` y el texto del link) MUST pasar por
  escape HTML, comillas incluidas.
- El remitente visible MUST salir de `invitation_sender_name` e `invitation_sender`; ningún texto del
  mensaje MUST salir de la petición HTTP.

(Previously: el asunto era `Te dieron acceso a la Base de Conocimiento de Tekiio`; el cuerpo era una
sola oración `Hola {nombre}, {admin} te dio acceso a la Base de Conocimiento de Tekiio. Ingresá con tu
cuenta de Google de Tekiio en {link}.`; el saludo sin nombre era `Hola,`; quien da de alta sin nombre
se mostraba como `Un administrador`; y la función recibía también el nombre de quien da de alta.)

#### Scenario: asunto y cuerpo exactos

- **GIVEN** destinatario "Lucía" y `https://kb.example.com`
- **WHEN** se arma el mensaje
- **THEN** el asunto es el de la tabla y el texto plano es `Hola Lucía:`, línea en blanco, `Te damos la bienvenida a la Base de Conocimiento de Tekiio. Ya podés empezar a usarla.`, línea en blanco, `Para ingresar, entrá a https://kb.example.com con tu cuenta de Google de Tekiio.`, línea en blanco, `El equipo de Tekiio`
- **AND** la versión HTML contiene los mismos cuatro párrafos, uno por `<p>`, con el link como `<a href="https://kb.example.com">https://kb.example.com</a>`
- _Verificación pytest (unit):_ `test_invitation_message_has_the_exact_subject_text_and_html`

#### Scenario: sin nombre, el saludo cae a `Hola:`

- **GIVEN** un nombre de destinatario vacío o de solo espacios
- **WHEN** se arma el mensaje
- **THEN** el texto plano empieza con `Hola:` y la HTML contiene `<p>Hola:</p>`
- _Verificación pytest (unit):_ `test_invitation_message_falls_back_to_a_bare_hola`

#### Scenario: un nombre con espacios en los extremos se recorta

- **GIVEN** un nombre de destinatario `  Lucía `
- **WHEN** se arma el mensaje
- **THEN** el saludo es `Hola Lucía:`
- _Verificación pytest (unit):_ `test_invitation_message_strips_the_name_it_keeps`

#### Scenario: un nombre o una URL con HTML no inyectan marcado

- **GIVEN** un destinatario llamado `<script>alert(1)</script>` y una URL `https://x"><script>alert(2)</script>`
- **WHEN** se arma el mensaje
- **THEN** la versión HTML contiene ambos valores escapados, no contiene la forma cruda de ninguno y ninguna etiqueta `<script>`
- _Verificación pytest (unit):_ `test_invitation_message_escapes_name_and_link_in_html` (mutante obligatorio: quitar el escape del nombre y, por separado, el del link)

#### Scenario: la HTML no carga recursos remotos

- **GIVEN** cualquier mensaje armado
- **WHEN** se inspecciona la versión HTML
- **THEN** no contiene `<img`, `src=` ni `url(`
- _Verificación pytest (unit):_ `test_invitation_message_html_has_no_remote_resources`
