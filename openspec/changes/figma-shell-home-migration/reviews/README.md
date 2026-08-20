# Por qué este cambio no tiene `receipt.json`

**Resumen:** el review se hizo, está documentado y tiene evidencia. Lo que NO existe es
un receipt nativo content-bound, y la razón es un desajuste entre el modelo de target de
la herramienta y cómo se trabajó esta branch. Se decidió NO fabricar uno.

## Qué se ejecutó realmente

Ver `policy.md` para la clasificación de riesgo completa con su rastro de auditoría.

| Operación | Tier | Lentes | Resultado |
|---|---|---|---|
| Review inicial post-apply (commits 1..22) | High | 4R completo | 3 CRITICAL, corregidos; validador de fix-delta acotado → `APPROVE` |
| Delta posterior al validador (commits 23..36) | Medium | `review-reliability` | 0 CRITICAL, 4 informativos, corregidos |
| Delta final (commits 23..51) | Medium | `review-reliability` | 0 CRITICAL, 5 informativos, 4 corregidos + 1 registrado |

C1 y C2 del 4R fueron corroborados de forma independiente por dos lentes ciegas entre
sí. Toda la evidencia —hallazgos, mutaciones que los prueban, y los gates
re-ejecutados— está en `../apply-progress.md` y `../verify-report.md`.

## Por qué no hay receipt

`gentle-ai review-start` modela su target como `current-changes`: el diff del **working
tree sin commitear**. Se ejecutó con el árbol limpio, y el resultado fue un target vacío:

```
base_tree      14ed30134628d29a8be533578019f560cb6bcf64
candidate_tree 14ed30134628d29a8be533578019f560cb6bcf64   ← idéntico
paths          []
```

El lineage quedó creado en estado `reviewing` (generation 1) en el store CAS de
`.git/gentle-ai/review-transactions/v1/figma-shell-home-migration/`, pero **atesta un
conjunto de cambios vacío**.

Llevarlo a estado terminal produciría un `receipt.json` content-bound a un diff vacío.
Un gate de pre-PR lo validaría sin objeción, y quien lo lea concluiría que las 51
commits fueron revisadas bajo receipt — cuando lo que el receipt cubre es la nada.

Ese artefacto sería una afirmación falsa en un documento duradero con apariencia de
autoridad. Se decidió no crearlo. El lineage vacío se deja en el store porque es
append-only por diseño; esta nota existe para que no se lo confunda con un review en
curso.

## Qué esperar en el gate del PR

`review-validate` va a reportar **missing**. Según la tabla de acciones del contrato,
`missing` significa "iniciar explícitamente después de implementación/post-apply". La
lectura correcta acá es: el review se hizo, el receipt nativo no se pudo emitir, y la
evidencia vive en los artefactos de openspec en vez de en el store CAS.

## Para los lotes #2 al #5 — el arreglo de proceso

Ejecutar `gentle-ai review-start` **ANTES de commitear**, con el árbol sucio. Ese es el
flujo para el que la herramienta está construida: el target se congela sobre los cambios
del working tree, las lentes corren contra ese snapshot inmutable, y el receipt queda
ligado a contenido real.

El error de este lote fue commitear a medida que se avanzaba y correr el review después.
Funcionó para encontrar defectos —encontró tres CRITICAL que 561 tests verdes no vieron—
pero dejó al ciclo de vida formal sin nada a lo que agarrarse.
