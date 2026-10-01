# Delta for frontend-design-system

Base: `openspec/specs/frontend-design-system/spec.md`. Cambio: `hide-chat-collection-selector`.

`components/molecules/CollectionSelector.tsx` se borra (el chat ya no ofrece selector de colección,
`chat-query §el-chat-no-ofrece-ningun-control-de-coleccion`). Este requirement lo nombraba en su
lista de archivos; un MUST sobre un archivo que no existe queda colgado. El guard
(`tests/unit/no-hardcoded-colors.test.ts`) barre por glob y no por lista, así que no cambia.

## MODIFIED Requirements

### Requirement: no-hardcoded-color-literals

Los archivos que llevaban literales de color hardcodeados de modo claro (`bg-white`,
`border-gray-*`, `text-gray-*`, `bg-gray-*`, `hover:bg-gray-*`) MUST tener
cada ocurrencia reemplazada por la clase de token equivalente, sin cambio de markup ni
de comportamiento: `app/(app)/sources/page.tsx`, `app/(auth)/login/page.tsx`,
`components/atoms/SourceTypeSelector.tsx`,
`components/molecules/SourceConfigFields.tsx`,
`components/organisms/ChatComposer.tsx`, `components/organisms/ChatPanel.tsx`,
`components/organisms/CreateSourceForm.tsx`.
(Previously: la lista tenía 8 archivos e incluía `components/molecules/CollectionSelector.tsx`, que
se borró en `hide-chat-collection-selector`; los 7 restantes no cambian.)

#### Scenario: no queda ninguna clase literal hardcodeada en los 7 archivos

- GIVEN los 7 archivos después del parche
- WHEN se busca por grep los patrones literales listados
- THEN no se encuentra ninguna coincidencia
- _Verificacion vitest:_ `test_no_hardcoded_color_literals_remain`

#### Scenario: los componentes parcheados conservan su comportamiento existente

- GIVEN los suites de tests preexistentes de los 7 archivos
- WHEN se corren después del parche de literal a token
- THEN pasan sin modificación — solo cambiaron nombres de clase
