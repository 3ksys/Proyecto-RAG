# Delta de client-catalog-extraction

| Campo | Valor |
|---|---|
| Capability | `client-catalog-extraction` |
| Spec base | `openspec/specs/client-catalog-extraction/spec.md` |
| Cambio | `extraccion-solo-tema-principal` (carril Chico: sin migración, sin capability nueva, sin auth/RLS) |
| Origen | Medido en dev el 2026-12-14: el backfill a `v2` dejó una fuente en `failed`/`llm_response`. Un PDF de reunión de estado que nombra 25 clientes agotó `max_tokens=2048` (entrada 3388 tokens, `stop_reason=max_tokens`); el SDK descarta el JSON parcial del `tool_use` y entrega `input = {}`, y `_parse_items({})` lo reportó como "payload no es una lista de objetos", ocultando la causa real |

**Decisión de producto (vigente, no se modifica):** un documento pertenece a un cliente solo cuando ese
cliente es su tema principal; las menciones al pasar se excluyen.

**Causa raíz:** el prompt y el esquema de `v2` le piden al modelo listar **todos** los clientes con su
`role` y su evidencia. Un documento que nombra a muchos clientes gasta el presupuesto de salida en ítems
`mention` que la guarda descarta de todos modos.

**Decisión de diseño:** el modelo informa **solo** los temas principales y omite las menciones. El
campo `role` (`enum`, requerido) y la guarda se conservan como defensa en profundidad: un ítem
`mention` que se cuele sigue descartándose. `EXTRACTOR_VERSION` **no sube** (sigue `v2`): los vínculos
producidos son idénticos —la guarda ya descartaba las menciones—, así que re-correr el backfill con
`--include-failed` re-selecciona únicamente las fuentes que fallaron. No se sube `max_tokens`: con solo
temas principales en la salida 2048 sobra, y subirlo escondería la próxima regresión. El código de error
sigue siendo `llm_response`.

Barrido de specs principales: `llm-generation` (contrato de `generate_tool`, lleva su propio delta) y
`custom-spans-llm-rag` (span `llm.generate`, no se ve afectado: el truncamiento se lanza después de
registrar el uso). Ningún otro requirement norma el texto del prompt ni el error de truncamiento.

## MODIFIED Requirements

### Requirement: solo-el-tema-principal-atribuye-un-documento-a-un-cliente

La llamada forzada al LLM (`record_clients`) MUST exigir en cada ítem un campo `role` con valores
`main_subject | mention`, y el prompt MUST explicar la distinción con los ejemplos de la decisión de
producto. El prompt MUST instruir al modelo a informar **solo** los clientes que son el tema principal
del documento y a **omitir** los que apenas se nombran al pasar (una reunión de estado, un reporte o una
planilla que enumera empresas no lista ninguna); si ningún cliente es el tema principal, MUST pedir una
lista vacía. Solo un ítem con `role` exactamente igual a `main_subject` MUST poder atribuir el
documento a un cliente. Un ítem con `role = mention`, sin `role` o con cualquier otro valor MUST
descartarse (falla cerrada) en la guarda determinística, **antes** de la consolidación de alias: no
crea cliente, no crea alias y no crea vínculo. Los ítems descartados por rol cuentan como rechazados en
el span.

#### Scenario: un cliente mencionado al pasar no se atribuye

- **GIVEN** un ítem con evidencia y mención presentes en la entrada y `role = mention`
- **WHEN** pasa la guarda
- **THEN** el ítem se rechaza
- _Verificación pytest (unit, mutación: conservar los `mention`):_ `test_attribution_guard_drops_a_client_that_is_only_mentioned`

#### Scenario: un rol ausente o desconocido falla cerrado

- **GIVEN** ítems por lo demás válidos con `role` ausente, vacío, `other`, `Main_Subject` y `main subject`
- **WHEN** pasan la guarda
- **THEN** los cinco se rechazan
- _Verificación pytest (unit, `parametrize`, mutación: descartar solo `mention`):_ `test_attribution_guard_drops_an_item_without_a_known_main_subject_role`, `test_an_item_without_role_is_not_attributed`

#### Scenario: en una lista mixta solo se vincula el tema principal

- **GIVEN** una propuesta para Ripio que menciona a López Hermanos como referencia
- **WHEN** la extracción escribe
- **THEN** la fuente queda vinculada solo a Ripio y no se crea alias ni cliente para López Hermanos
- _Verificación pytest (unit):_ `test_attribution_guard_keeps_only_the_main_subjects_of_a_mixed_list`, `test_only_the_main_subject_is_linked_and_a_mention_creates_no_client`

#### Scenario: el esquema de la herramienta exige el rol

- **GIVEN** cualquier extracción
- **WHEN** se llama al LLM
- **THEN** el ítem del esquema declara `role` con `enum = ["main_subject", "mention"]` como requerido, y el prompt explica la distinción con los ejemplos de la decisión de producto: propuesta, BRD o contrato del cliente como `main_subject`; reunión de estado, reporte o planilla que enumera empresas como mención; propuesta conjunta como único caso de varios temas principales; ante la duda, no es tema principal
- _Verificación pytest (unit):_ `test_the_tool_schema_requires_a_main_subject_or_mention_role`

#### Scenario: un documento que nombra a muchos clientes no pide listarlos

- **GIVEN** cualquier extracción, en particular la de una reunión de estado que nombra a 25 clientes del catálogo
- **WHEN** se llama al LLM
- **THEN** el prompt instruye informar solo los clientes que son el tema principal, no listar los que apenas se nombran al pasar, y devolver una lista vacía si ninguno lo es; la descripción de la herramienta dice que registra los clientes que son el tema principal (posiblemente ninguno); el `role` sigue siendo requerido
- _Verificación pytest (unit, mutación: revertir la instrucción de omitir las menciones):_ `test_the_prompt_asks_for_main_subjects_only_and_omits_mentions`

### Requirement: fallas-de-extraccion-reintentables-y-terminales

Una indisponibilidad del LLM (throttling o timeout) MUST reintentar el job con espera creciente hasta
el máximo de intentos del worker (4); en el último intento el estado MUST quedar `failed` con
`last_error_code = 'llm_unavailable'`. Una respuesta inválida del LLM MUST dejar `failed` con
`llm_response` sin reintentar; esto incluye una respuesta truncada por `max_tokens`, que el adaptador
del LLM reporta como `LLMResponseError` (`llm-generation` §`generate-tool-retorna-dict-del-tool-use-input`)
y que MUST NOT confundirse con un payload vacío válido. Ninguna falla de extracción MUST cambiar el
estado de la fuente ni afectar su ingesta.

#### Scenario: throttling agota los reintentos y queda failed

- **GIVEN** un LLM que lanza `LLMUnavailableError` en cada intento
- **WHEN** el job corre hasta agotar `max_tries`
- **THEN** se ejecutó 4 veces, el estado es `failed` con `llm_unavailable`, y `sources.status` sigue `completed`
- _Verificación pytest (unit):_ `test_extraction_retries_llm_unavailable_then_fails`

#### Scenario: una respuesta inválida falla sin reintento

- **GIVEN** un LLM que lanza `LLMResponseError`
- **WHEN** corre el job
- **THEN** se ejecutó una vez y el estado es `failed` con `llm_response`
- _Verificación pytest (unit):_ `test_extraction_fails_once_on_llm_response_error`

#### Scenario: una respuesta truncada por max_tokens deja failed con llm_response

- **GIVEN** un LLM cuyo adaptador lanza `LLMResponseError` por truncamiento a `max_tokens`
- **WHEN** corre la extracción
- **THEN** el estado es `failed` con `last_error_code = 'llm_response'`, sin reintento y sin vínculos escritos, y la fuente sigue elegible para `--include-failed`
- _Verificación pytest (unit):_ `test_llm_response_error_is_failed_without_a_retry_even_on_the_first_try`
