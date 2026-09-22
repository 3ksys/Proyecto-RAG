# Ledger del review — `bitacora-usable-y-colecciones`

| | |
|---|---|
| **Fecha** | 22 de septiembre de 2026 |
| **Carril** | Medio → **una** lente, por riesgo dominante de conducta y tests |
| **Lente** | `review-reliability` |
| **Target** | 14 commits, 37 archivos, 2.606 inserciones |
| **Estado** | 6 hallazgos, 0 BLOCKER, todos corregidos en una transacción única |

> **No es un receipt.** Los lineages del store siguen siendo génesis-only, así que no hay receipt
> validable y no se abrió lineage formal. Ningún gate valida este archivo.

## Por qué una sola lente

Carril Medio: varios módulos de frontend, **sin migración, sin auth, sin RLS**. El riesgo dominante
es conducta, estado y regresiones, así que la tabla de riesgo elige `reliability`. El 4R se reserva
para seguridad, permisos, pérdida o exposición de datos, e integración con procesos.

## Hallazgos

| ID | Severidad | Evidencia | Unidad |
|---|---|---|---|
| RELI-001 | CRITICAL | determinista | U1 |
| RELI-002 | CRITICAL | determinista | U2 |
| RELI-003 | WARNING | determinista | U3 |
| RELI-004 | WARNING | determinista | U4 |
| RELI-005 | WARNING | inferencial | U5 |
| RELI-006 | SUGGESTION | determinista | U6 |

Los dos severos son **deterministas**, así que quedaron corroborados leyendo y **sin gastar
refutación**. El orquestador verificó los dos de forma independiente.

### El hallazgo central: el arreglo reintrodujo el defecto que arreglaba, dos veces

Este cambio existía para cerrar una pantalla que **afirmaba algo falso**: decía "no hay eventos"
cuando había 22 y lo que faltaba era elegir una colección. El arreglo introdujo **dos afirmaciones
falsas nuevas**.

**RELI-001.** `useCollections()` se desestructura tomando sólo `data`; **`isError` nunca se lee**. Si
esa petición falla, el valor queda indefinido para siempre y la pantalla pide *"elegí una
colección"* **sin montar ningún selector y sin ningún mensaje de error**. El usuario recibe una
instrucción que nombra un control que no existe. Y el estado de error es **indistinguible del de
carga** que el batch 2 había agregado — el test de ese estado asserta el mismo DOM, así que **ningún
test los separaba**.

**RELI-002.** El encabezado "Última corrida" se oculta al paginar hacia atrás, pero los cambios de
filtro **resetean la pila de cursores**, así que con un filtro activo vuelve a montarse mostrando el
evento más nuevo **del subconjunto filtrado**, con su fecha y su identificador, rotulado como la
última corrida. **El docstring del módulo declara la invariante contraria**, textualmente: *"se
oculta en vez de mentir"*. La sostiene para el eje de paginación y no para el de filtro.

Es la tercera vez en tres ciclos que el review encuentra esa forma: **el código hace algo distinto
de lo que su propio comentario afirma**.

### Dos hallazgos sobre la verificación misma

**RELI-004 — un mutante que este cambio creó.** La guarda del botón pasó a mirar "colección
consultable", pero el único test la ejercita con el store vacío, donde la forma vieja y la nueva se
comportan igual. La mutación que corrió `apply` fue sobre la versión **anterior** a esa divergencia.

**RELI-005 — una mitad del spec verificada por proxy sintáctico.** El scenario pide que `/sources`
conserve el conjunto completo, y lo implementado era un barrido que exige que cierta cadena no
aparezca en cuatro archivos. La corrección lo demostró: un filtrado escrito para evadir el barrido
—componiendo la cadena en tiempo de ejecución— **pasa el test sintáctico** y rompe `/sources`.

## Qué corrigió la corrección de su propio brief

**Pedía de más en U2.** El brief del orquestador nombraba los tres handlers que vacían la pila, pero
sólo dos producen la mentira: **el tamaño de página no recorta el conjunto**, así que ocultar el
encabezado ahí habría escondido un dato **correcto**. La guarda quedó sobre el filtro, con un test
que fija esa frontera.

**Y su supuesto sobre U6 era falso.** El orquestador afirmó que el typecheck cubriría la deriva del
stub porque el campo nuevo no es opcional. **`apps/frontend/tsconfig.json` excluye `tests/e2e`**, o
sea que 8 archivos TypeScript no tienen ningún gate de tipos. El rojo hubo que producirlo con una
configuración acotada temporal. Queda como **deuda declarada**: extenderlo cuesta poco, porque el
árbol entero da cero errores hoy.

## Lo que este review dice sobre el proceso

Una sola lente, 5,3 minutos de reloj, y encontró que **el arreglo de un defecto lo reintrodujo en
dos estados nuevos**. Eso no es un fallo de quien implementó: es la propiedad del defecto.

**Cada estado nuevo que agrega una pantalla es una oportunidad nueva de afirmar algo que los datos
no sostienen**, y el instinto de "ya lo cubrí" es justamente lo que lo deja pasar. La defensa no es
más cuidado: es preguntarse, por cada rama de render, **qué sabe el cliente en ese momento** y
prohibirle afirmar lo demás.
