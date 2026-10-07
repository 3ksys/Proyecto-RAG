# Análisis de modelo LLM — Costo y español: GLM (Z.AI) vs Claude (Haiku/Sonnet)

| Campo | Valor |
|-------|-------|
| Versión | 1.0.0 |
| Fecha | 2026-07-02 |
| Alcance | Decisión del modelo LLM del **hot path** del RAG (nodos `query_analyzer` + `generator`) |
| Modelos comparados | Claude Sonnet 4.6, Claude Haiku 4.5, GLM-4.6 / GLM-4.5 / GLM-4.5-Air (Z.AI/Zhipu) |
| Estado actual | **Haiku 4.5** en el hot path; **Sonnet 4.6** en el `validator` (safety-net). |
| Pregunta que responde | ¿Conviene migrar el generator a un modelo chino GLM por costo? ¿El requisito de responder en **español** es una limitante para GLM? |
| Basado en | Pricing en vivo (2026-07-02) + código + benchmarks públicos. Verificado adversarialmente |

> 🎯 **TL;DR.** GLM-4.6 es solo **~1.8x más barato que Haiku por query** (NO el "10-20x" que se decía — eso era contra modelos premium o contra la subscription, no contra Haiku). Ese margen ya fino se erosiona por el **tokenizer tax en español** (~+15-25% tokens) y por un **riesgo de code-switching** sobre un camino de generación sin red. Sumado a que el español de Claude está **medido y es first-class** (Haiku 4.5 = 96.4%) y el de GLM **no tiene ningún benchmark publicado**, la recomendación es **mantener Haiku hoy**. El único blocker real es la **falta de un eval propio**, no una debilidad probada de GLM.

> ⚠️ **Naturaleza de los números.** El costo por query usa un **perfil de tokens estimado** (~4.250 in / ~425 out); los actuals por query ya se loggean (`cost_usd` en cada respuesta) pero todavía no hay muestra persistida. Los precios de GLM son **volátiles** (capturados 2026-07-02). El tokenizer tax GLM-específico es una **estimación por analogía** (Qwen3/DeepSeek), no un dato duro de GLM-4.5. Todo lo marcado como estimado debe cerrarse con la medición empírica de la §5.

---

## 1. Comparativa de costos

Precios on-demand, USD por 1M de tokens. Sonnet/Haiku verificados contra `application/services/pricing.py` (`_RATES_USD_PER_1M`) y contra Bedrock; GLM contra la página oficial de Z.AI.

| Modelo | Dónde | Input $/1M | Output $/1M | vs Haiku (in) | vs Haiku (out) | Rol en el RAG |
|--------|-------|-----------:|------------:|:-------------:|:--------------:|---------------|
| **Sonnet 4.6** | Bedrock (`us.` inference profile, sin premium) | $3.00 | $15.00 | 3.0x más caro | 3.0x más caro | `validator` — safety-net estricto |
| **Haiku 4.5** | Bedrock — **ya deployado** | $1.00 | $5.00 | 1.0x (baseline) | 1.0x (baseline) | hot path: `query_analyzer` + `generator` |
| **GLM-4.6** | Z.AI oficial (PAYG, USD nativo) | $0.60 | $2.20 | 0.60x (–40%) | 0.44x (–56%) | flagship GLM — requeriría adapter nuevo + egress |
| **GLM-4.5** | Z.AI oficial (PAYG) | $0.60 | $2.20 | 0.60x (–40%) | 0.44x (–56%) | idéntico a 4.6 en precio |
| **GLM-4.5-Air** | Z.AI oficial (PAYG) | $0.20 | $1.10 | 0.20x (–80%) | 0.22x (–78%) | tier chico — el único con gap real, **pero modelo menos capaz** |

> **Cross-check (OpenRouter, provider Z.AI, +~5% fee de crédito no incluido):** GLM-4.6 $0.43 / $1.74; GLM-4.5 $0.60 / $2.20; GLM-4.5-Air $0.13 / $0.85. Aún al precio más bajo de OpenRouter, GLM-4.6 sigue siendo ~2.3x más barato que Haiku en input — **ni cerca del 10-20x.**

### 1.1 Costo por query (perfil ~4.250 in / 425 out)

```
GLM-4.5-Air   ≈ $0.0013   (0.13¢)   ← más barato, pero modelo más chico (no like-for-like)
GLM-4.6/4.5   ≈ $0.0035   (0.35¢)
Haiku 4.5     ≈ $0.0064   (0.64¢)   ← lo que corremos hoy
Sonnet 4.6    ≈ $0.0191   (1.91¢)   ← si el hot path corriera acá
```

Cuenta (GLM-4.6): `4.250/1M × $0.60 = $0.00255` (input) + `425/1M × $2.20 = $0.000935` (output) ≈ **$0.0035/query**.

El delta real de pasar el hot path de **Haiku → GLM-4.6 es ~$0.003/query.** Micro en absoluto; el análisis siguiente muestra que ni siquiera ese micro-ahorro sobrevive intacto en cargas en español.

---

## 2. El reframe del "10-20x" — por qué no aplica contra Haiku

En notas previas figuraba "GLM ~10-20x más barato que Claude". **Contra Haiku, es engañoso:**

- GLM-4.6 / GLM-4.5 vs Haiku: **0.60x input, 0.44x output** → ~1.7-2.3x más barato, **no 10-20x**. Por query, ~1.8x.
- GLM-4.5-Air vs Haiku: ~4.5-5x más barato — pero es un **modelo más chico**, no un peer de Haiku.

¿De dónde salía el "10-20x"? De comparar contra lo que **no** corremos:

1. **Modelos premium.** GLM-4.6 vs **Opus/Sonnet** sí cae en la banda ~5-25x.
2. **El GLM Coding Plan.** Una subscription de tarifa plana para herramientas de coding (Claude Code / Cline). Amortizado sobre uso pesado parece 10-20x más barato que Claude premium por-token — pero **no es per-token** y es base equivocada para un costo por query de RAG.

**Conclusión:** contra el modelo que realmente corremos (Haiku), la ventaja real de GLM es ~1.8x por query, no 10-20x.

---

## 3. El español como limitante

La pregunta clave: **¿el requisito de responder en español es una limitante para los modelos chinos?** Respuesta: **sí, pero matizada** — no porque GLM no pueda escribir español, sino por dos headwinds concretos que pegan justo en nuestro caso.

### 3.1 Calidad del español: capaz, pero NO medido

- **GLM puede escribir español, y probablemente bien.** La mejor evidencia: una evaluación **durísima** de GLM-4.6 en español (Bustelo, Medium) le pegó a todo —comportamiento, alucinaciones— pero **no se quejó ni una vez** de la gramática ni la fluidez. Cuando el crítico destroza el producto pero no menciona el idioma, el idioma estaba bien.
- **Pero no hay NINGÚN benchmark de español publicado para GLM-4.5/4.6.** Ni en los papers técnicos (arXiv 2406.12793, 2508.06471), ni en MMLU-ProX, ni en Global-MMLU-Lite, ni en BenchLM. Los model cards de HuggingFace taggean **solo inglés y chino**. El corpus se describe como *"multilingual (mostly English and Chinese)"* → el español es **long-tail**.
- El claim marketinero *"24+ languages, strong in Spanish"* viene de un sitio promocional (glm45.org), **no** de fuente primaria. **Ignorar.**
- **Claude, en cambio, está medido y es first-class:**

  | Modelo | Español (% de su performance en inglés, MMLU-relative) |
  |--------|:------------------------------------------------------:|
  | Haiku 4.5 (lo que corremos) | **96.4%** — su **mejor** idioma no-inglés |
  | Sonnet 4.5 | 98.2% |

  (No hay número oficial para "Sonnet 4.6"; el 98.2% es de 4.5 como proxy same-family. Anthropic incluso publica sus docs traducidos al español.)

> ⚖️ **Honestidad (corrección del verificador):** "no medido" **≠** "peor". La ausencia de benchmark no es evidencia de debilidad, solo de estatus desconocido. GLM casi seguro cumple el "Bar 1" (español natural); lo que falta es **medirlo en nuestro corpus**.

### 3.2 Tokenizer tax — el dato duro que casi nadie mira

Los tokenizers de familia china **gastan más tokens por palabra en español** que los occidentales:

| Tokenizer | Tokens/palabra en español (SIB-200) |
|-----------|:-----------------------------------:|
| Llama 4 Maverick (occidental) | **1.31** (el mejor) |
| Media de 10 tokenizers | 1.46 |
| **Qwen3 (familia china)** | **1.61** (el PEOR de los 10) |

**+22.9%** entre el mejor y el peor (arXiv 2605.24718, *"The Tokenizer Tax Across 25 European Languages"*). Un vocabulario optimizado para chino gasta menos merges en subpalabras latinas → el español se fragmenta en más pedazos.

**Honestidad:** GLM **no** estaba en ese estudio (Qwen3/DeepSeek son los stand-ins chinos). El único número GLM-específico es del tokenizer **viejo** (chatglm3, ~+38% en latín); GLM-4.5 usa un vocab más nuevo (151.552 tokens) que **probablemente es más eficiente**. Estimación defendible: **+15-25% más tokens en español**, no un valor fijo.

**Impacto en el costo:** costo efectivo = precio/token × tokens/query. Si GLM emite ~20% más tokens (input Y output son español), el ahorro efectivo cae de **~1.8x hacia ~1.4-1.5x**.

> ⚠️ Ese "1.4-1.5x" es un **estimado apilado** (analogía de tokenizer + mix de tokens + precio), **no aritmética cerrada**. La dirección es sólida; el número exacto se mide (§5). No presentarlo como cerrado.

### 3.3 Riesgo arquitectónico — el idioma llega al usuario sin red

Verificado en código:

- El `generator` escribe la respuesta en español y va **directo a `END`** ([rag/graph.py](../../apps/backend/src/mobeats_kb/rag/graph.py)).
- El `validator` (Sonnet 4.6) está en un **branch aparte** (`validate`) y chequea **grounding, no fluidez**. No post-procesa la respuesta del generator.
- El prompt del generator ([rag/nodes/generator.py `_GROUNDING_SYSTEM_PROMPT`](../../apps/backend/src/mobeats_kb/rag/nodes/generator.py)) **NO tiene un pin de idioma** — no dice "responde siempre en español". Depende de que el modelo **infiera** el español del contexto.

**Por qué importa:** Claude infiere español confiable (es first-class para él). Un modelo chino-first, **sin pin**, es el peor caso documentado para code-switching. La guía de migración de Cerebras avisa que GLM-4.6 *"can sometimes switch languages"* y recomienda pinear con *"Always respond in [language]"*; hay un issue (#143) de caracteres chinos colándose en output. Cualquier drift a inglés/chino **le llega directo al usuario porque nada downstream lo caza.**

> ⚖️ **Honestidad (corrección del verificador):** la evidencia de code-switching es de contexto de **código** y warnings cross-model, **no** de prosa en español fallando. Y se **mitiga con una línea** de prompt. Es un riesgo real pero **barato de tapar** — no sobredimensionarlo.

---

## 4. Veredicto y tradeoffs

> **Mantener Haiku 4.5 en el hot path hoy.** El único blocker real es la **falta de un eval propio de GLM en español**, no una debilidad probada.

**Por qué no cierra el swap a GLM (a este margen):**

1. **Costo:** la ventaja es ~1.8x por query, y el tokenizer tax en español la baja hacia ~1.4-1.5x efectivo. Delta absoluto ~$0.003/query.
2. **Calidad/consistencia:** español de GLM **capaz pero no medido**, con riesgo de code-switch sobre un generator **sin red** (el validator mira grounding, no fluidez). Claude tiene español **medido y first-class**.
3. **SDK lock (ver [engram #762] / ADR-026):** cambiar Haiku por otro Claude = **1 línea** (`bedrockFastModelId`), mismo SDK, misma cuenta, mismo formato de tools nativo Anthropic. GLM = adapter nuevo (o `AsyncAnthropic(base_url=...)` contra su endpoint anthropic-compatible, que **no garantiza 1:1** en tools) + mapeo de tool-format + re-validación completa + tocar import-linter.
4. **Governance / data egress:** Haiku ya está en la cuenta Bedrock, **dentro del trust boundary de AWS**. GLM implica key nueva + **cada query egresa a un provider chino** (Z.AI/Zhipu) → conversación de compliance y data-residency para una KB con contenido potencialmente sensible.

**El contrapunto justo:** si (a) se pinea *"responde SIEMPRE en español"* en el prompt del generator **y** (b) un eval propio muestra que el español grounded de GLM está a la par → la limitante se vuelve **menor** y GLM pasa a ser una jugada de costo defendible. Hoy el blocker es la **ausencia de evidencia medida** + el prompt sin pin.

**Ya nos quedamos con la jugada grande y gratis:** Haiku capturó un **3x limpio vs Sonnet** dentro del stack existente, con 1 línea de config, sin vendor nuevo y sin datos saliendo de AWS.

---

## 5. Cómo cerrarlo empíricamente (~1 hora)

Dos mediciones **independientes** — no confundirlas:

### 5.1 Conteo de tokens (settlea costo/tokenizer, ~10 min)
- Tomar **N=50-100** queries reales del corpus Tekiio **con sus chunks recuperados** (input real del generator).
- Pasarlas por el tokenizer real de **GLM-4.6** y el de **Haiku 4.5**. Contar input **y** output.
- Calcular costo efectivo por query = precio/token × (input+output). Si GLM da **>15%** más tokens, el 1.8x ya se erosionó — con el multiplicador **real**, no estimado.

### 5.2 Blind quality compare (settlea la generación en español, ~30-45 min)
- Mismas N queries. Generar con **GLM-4.6** (dos veces: con y sin el pin de idioma) y con **Haiku 4.5**, mismo prompt de generator.
- Sacar los labels del modelo. **2-3 revisores nativos** scorean:
  - **(a) code-switching / caracteres no-español** → flag binario (**el defecto asesino**)
  - **(b) fluidez / naturalidad** (1-5)
  - **(c) corrección de términos técnicos** en español
  - **(d) grounding / fidelidad de citas** vs los chunks

**Regla de decisión:** GLM-pineado con **cero code-switch** + fluidez a **~0.3** de Haiku + overhead de tokens **<15%** → GLM es un generator más barato viable. Si code-switchea, o la fluidez queda atrás, o el overhead se come el descuento → **Haiku**. Con datos, no con prejuicio.

---

## 6. Fuentes, metodología y caveats

### Metodología
Pricing traído en vivo (2026-07-02) de 3 fuentes en paralelo (AWS Bedrock oficial, docs.z.ai, OpenRouter como cross-check), sintetizado y **verificado adversarialmente** (aritmética + fairness). El verificador de la sección español actuó como **abogado de GLM** para controlar sesgo de confirmación; dictaminó `is_fair: true` con dos correcciones (el "1.4-1.5x" es estimado apilado; el riesgo de code-switch estaba levemente sobredimensionado), ya incorporadas arriba.

### Fuentes principales
- **Precios Claude/Bedrock:** `application/services/pricing.py` (code-verified) + tabla canónica de Anthropic (Bedrock espeja las tarifas; `us.` inference profile sin premium). La página live de AWS devolvió un snapshot viejo (listaba Claude 3.5 a $6/$30) → anclado a la tabla canónica vía WebSearch.
- **Precios GLM:** `docs.z.ai/guides/overview/pricing` (oficial, USD nativo) + `openrouter.ai/z-ai` (cross-check).
- **Español de GLM:** arXiv 2406.12793 (corpus "mostly English and Chinese"), 2508.06471 (sin tablas multilingües), HF model cards (en+zh), Cerebras migration guide (code-switch warning), issue zai-org/GLM-4.5 #143, reviews en español (Bustelo/Medium, cursosdesarrolloweb.es). MMLU-ProX / Global-MMLU-Lite / BenchLM: **sin entrada GLM**.
- **Español de Claude:** docs oficiales de multilingual-support de Anthropic (Haiku 4.5 = 96.4%, Sonnet 4.5 = 98.2%, MMLU-relative / MMMLU human-translated).
- **Tokenizer tax:** arXiv 2605.24718 (Tokenizer Tax, Spanish 1.31-1.61 tokens/palabra), 2604.14210 (chatglm3 +38% en latín), 2510.12389 (vocabulary allocation decisivo).

### Caveats
1. **Sin benchmark de español para GLM-4.5/4.6** en ninguna fuente. Toda afirmación de **calidad** de español de GLM es inferencial o anecdótica, **no medida**.
2. **Tokenizer tax GLM-específico = analogía** (Qwen3/DeepSeek). El vocab nuevo de GLM-4.5 puede reducir el penalty. Confirmar con §5.1.
3. **Perfil de tokens estimado** (~4.250/425). Todos los costos por query son aproximados hasta muestrear los actuals ya loggeados.
4. **Precios GLM volátiles**, capturados 2026-07-02. Z.AI oficial vs OpenRouter difieren (OpenRouter rutea a varios providers + fee); la tarifa first-party de Z.AI es la base justa.
5. **Naming Sonnet:** la tabla oficial de Anthropic lista Sonnet **4.5** (98.2%), no "4.6"; el 98.2% es proxy same-family.
6. **Bedrock +10%** en endpoints regionales (Sonnet $3.30/$16.50, Haiku $1.10/$5.50). Usamos el `us.` global → tarifa base.

---

