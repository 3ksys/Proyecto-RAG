# Tasks — `usuarios-buscador-orden-y-alta-honesta`

Carril **Chico** (sin migración, sin capability nueva, sin auth/RLS; solo frontend). Fuente
autoritativa: `specs/frontend-app-shell/spec.md` (ADDED
`la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo` y
`el-alta-de-usuario-no-promete-un-mail-que-no-se-envia`). Un solo lote, escritor único. Origen: P-10
y UAT-54779 (U-02a).

- **Strict TDD**: cada unidad arranca con su test en RED observado por aserción y recién después GREEN.
- EOL por archivo (el árbol mezcla CRLF y LF): verificar con `git diff --stat`.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas estimadas | ~900 (tests ~450, lib ~200, componentes ~150, spec/tasks ~200) |
| Riesgo de presupuesto 400 líneas | Medium (la mitad son tests y artefactos de openspec) |
| Entrega | PR único sobre `dev` (preferencia del usuario: un PR por cambio) |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Medium

## Fase 1 — Unidad A: buscador y orden en `/users` (P-10)

- [x] 1.1 **Normalizador compartido** `lib/textSearch.ts` (`normalizeSearchText`: minúsculas + sin
  diacríticos + trim). RED en `tests/unit/lib/textSearch.test.ts`.
- [x] 1.2 **Filtro de búsqueda** `filterUsersBySearch` en `lib/users/usersFilter.ts`, por celda, con
  etiquetas inyectadas. RED en `tests/unit/lib/usersFilter.test.ts`.
- [x] 1.3 **Orden** `lib/users/usersSort.ts` (`sortUsers`, `toggleUsersSort`, `UsersViewState`,
  `DEFAULT_USERS_VIEW`, `SORTABLE_USER_COLUMNS`). RED en `tests/unit/lib/usersSort.test.ts`.
- [x] 1.4 **Componentes**: `UsersFilterBar` (caja de búsqueda), `UsersTable` (`SortHeaderButton` +
  `aria-sort`), `UsersTableSection` (filtrar → ordenar → paginar), `users/page.tsx` (estado `view`,
  reset a página 1). RED en `UsersFilterBar.test.tsx`, `UsersTable.test.tsx`, `users-page.test.tsx`.

## Fase 2 — Unidad B: el alta deja de prometer un mail (U-02a, UAT-54779)

- [ ] 2.1 **Botón** "Crear usuario" / "Creando...". RED en `NewUserModal.test.tsx`.
- [ ] 2.2 **Estado de éxito** con link, "Copiar link" (feedback "Copiado"; fallo → link visible) y
  "Listo". Los tests viejos que afirmaban el cierre automático se reemplazan.
- [ ] 2.3 **Resolución tardía**: la resolución se ata al intento (ref de generación); cerrar o
  desmontar la invalida.
- [ ] 2.4 Grep de `invitación`/`invitacion`/`mail`/`correo` en componentes y en la página de usuarios:
  ningún texto promete un mail enviado.

## Fase 3 — Cierre

- [ ] 3.1 **Mutación**: (1) la búsqueda ignora el email; (2) normalizador sin plegado de acentos;
  (3) se ignora la dirección del orden; (4) la búsqueda no vuelve a la página 1; (5) se saltea el
  estado de éxito (el modal cierra como antes). Cada mutante muere por aserción.
- [ ] 3.2 **Gates**: `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`, vitest dirigido +
  guards transversales, suite completa de frontend una vez sin coverage,
  `python scripts/check-spec-citations.py`, `task ci:validate`.
- [ ] 3.3 **Pendientes**: P-10 `[x]` y a "Cerrados"; U-02 registra U-02a cerrado y U-02b abierto.
