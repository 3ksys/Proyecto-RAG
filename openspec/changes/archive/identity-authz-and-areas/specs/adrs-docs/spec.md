# Delta for adrs-docs

> Trazabilidad: `design.md` §5. ADR-002 (blacklist Valkey por `jti`, fail-closed) queda invalidado
> por el rediseño de revocación (Google no emite `jti`) — se marca **Obsoleto**, no se borra (un
> ADR es un registro histórico). Esto colisiona LITERALMENTE con la verificación de
> `adr-estado-decidido`, que hoy espera `Decidido`/`Accepted` en TODOS los ADRs de `docs/adr/*.md`
> sin excepción — un `grep` que corre contra "todos los ADRs creados en B0", y ADR-002 lo fue. Sin
> este delta, marcar ADR-002 como obsoleto rompería ese requirement por la letra, no solo por el
> espíritu. Se amenda para reconocer `Obsoleto` (el estado que `docs/adr/README.md` YA documenta
> como válido — "Estado — Decidido / Propuesto / Obsoleto" — pero que `adr-estado-decidido` nunca
> había permitido en su propia verificación, otra pieza de la misma clase de defecto: un documento
> nombraba una posibilidad que el requirement normativo no reconocía) como estado terminal legítimo,
> distinto de "Propuesto"/"Deprecado" (que SÍ siguen prohibidos para un ADR recién creado).

## MODIFIED Requirements

### Requirement: adr-estado-decidido

Todos los ADRs creados en B0 SHALL tener `## Estado` con el valor `Decidido` (o `Accepted`). No
MUST crearse ADRs con estado `Propuesto` o `Deprecado` en B0, porque estas decisiones ya estaban
confirmadas antes de comenzar el bloque.

**Un ADR posterior MAY transicionar su propio `## Estado` a `Obsoleto (superseded by ADR-{NNN})`**
cuando un cambio subsiguiente invalida su decisión — el mismo estado terminal que
`docs/adr/README.md` ya documenta ("Estado — Decidido / Propuesto / Obsoleto"), citando además el
ADR sucesor. `Propuesto`/`Deprecado` siguen prohibidos para ADRs de B0 y para cualquier ADR nuevo:
una decisión no se documenta como propuesta o depreciada, se documenta cuando ya está decidida, y se
retira explícitamente marcándola `Obsoleto` si deja de aplicar. El ADR sucesor citado MUST existir
como archivo en `docs/adr/`.

**(Previamente: el requirement no contemplaba ningún estado además de `Decidido`/`Accepted`, y su
verificación (`grep -A1 "## Estado" docs/adr/*.md | grep -v "Decidido\|Accepted"` debe devolver
vacío) rechazaría literalmente CUALQUIER ADR marcado `Obsoleto` — incluidos los de B0 — a pesar de
que `docs/adr/README.md` ya listaba `Obsoleto` como estado válido del formato. Este requirement se
amenda porque identity-authz-and-areas es el primer cambio de este repo que transiciona un ADR de
B0 (ADR-002) a ese estado, y sin la excepción el propio acto de marcarlo correctamente rompería
esta spec.)**

#### Scenario: todos los ADRs tienen estado Decidido, Accepted, u Obsoleto-con-sucesor

- **GIVEN** todos los archivos en `docs/adr/`
- **WHEN** se inspeccionan sus secciones `## Estado`
- **THEN** el valor es `Decidido`, `Accepted`, o `Obsoleto (superseded by ADR-{NNN})` donde
  `ADR-{NNN}` existe como archivo en el mismo directorio; ninguno dice `Propuesto`, `En revisión` o
  `Deprecado`
- _Verificación:_ `grep -A1 "## Estado" docs/adr/*.md | grep -v "Decidido\|Accepted\|Obsoleto"`
  devuelve vacío, Y cada `superseded by ADR-{NNN}` citado resuelve a un archivo real

#### Scenario: ADR-002 queda marcado Obsoleto (superseded by ADR-038), no borrado

- **GIVEN** `docs/adr/ADR-002-jwt-revocation-redis-blacklist.md`
- **WHEN** se lee su sección `## Estado` tras identity-authz-and-areas
- **THEN** dice `Obsoleto (superseded by ADR-038)` (o el número real asignado al ADR sucesor)
- **AND** el archivo sigue existiendo — el registro histórico de la decisión original no se borra
- _Verificación:_ `test -f docs/adr/ADR-002-jwt-revocation-redis-blacklist.md` y
  `grep "superseded by" docs/adr/ADR-002-jwt-revocation-redis-blacklist.md`
