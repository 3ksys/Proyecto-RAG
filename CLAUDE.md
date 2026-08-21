# Reglas de trabajo — mobeats-kb

Este archivo se carga en **cada** sesión, así que contiene únicamente lo que debe **regir**.
Los hechos viven en otro lado y no se duplican acá:

- **Stack, comandos, gates, umbrales de coverage** → `openspec/config.yaml` y el topic Engram
  `sdd-init/ai-knowledgebase`.
- **Evidencia, mediciones y descubrimientos** → Engram (`mem_search`).
- **Estado de un cambio en curso** → `openspec/changes/<change>/`.

---

## Velocidad — premisa nº 1 (decidido 2026-08-21, con medición)

Medido sobre el lote `conversation-domain-backend`: **7,3 h de wall clock de agentes**, repartidas
en **apply 82%**, planificación 14%, review 4%. El review es lo más barato y encontró los dos
CRITICAL; **apply es donde está el tiempo.**

1. **Docker arriba antes de cualquier fase que toque persistencia.** Los tests de integración usan
   testcontainers y solo necesitan el daemon; los puertos fijos son irrelevantes. Verificar con
   `docker version`, NUNCA con los puertos. Sin daemon, 46 tests de integración cuestan 30 s y dan
   cero señal: se auto-saltean y la suite reporta éxito igual.
2. **Suite completa UNA vez por cambio**, en la fase de gates. Dentro de apply, solo dirigido.
   El set dirigido MUST incluir siempre los guards transversales (`token-ledger`, `text-field`,
   contraste, `no-light-mode`) porque son los que cruzan archivos.
3. **Batches de apply por clúster de dependencias**, techo ~250k tokens. **Mantener el checkpoint
   del orquestador entre clústeres**: el batcheo es lo que atrapó tres errores de planificación
   antes de que llegaran al final.
4. **Tres carriles por RIESGO** (no por conteo de archivos — el tamaño NUNCA escala el tier):

   | Carril | Criterio | Proceso |
   |---|---|---|
   | **Chico** | sin migración, sin capability nueva, sin auth/RLS | spec delta de 1 página + tasks inline → apply 1 batch → 1 lente |
   | **Medio** | capability nueva o varios módulos, sin migración ni auth | explore corto + spec + tasks (sin propose ni design) → apply 1-2 batches → 1 lente |
   | **Grande** | migración, auth, RLS, permisos, multitenancy | ciclo completo + 4R |

   Revisable: si un cambio cosmético de muchos archivos cae en Chico y se revisa de menos, se
   ajusta el criterio.

## Medir, y declarar el carril

**Al empezar un cambio, declarar el carril en una línea** antes de elegir fases: "esto es Medio
porque agrega capability y no toca migración ni auth". Si se clasifica en silencio, una
clasificación equivocada es invisible; dicha en voz alta, el usuario la puede vetar antes de que
cueste.

**En cada checkpoint de fase, agregar una fila a `openspec/metrics/sdd-cycle-times.jsonl`.** El dato
ya llega solo: `duration_ms`, `subagent_tokens` y `tool_uses` vienen en la notificación del agente
que terminó. No hay que instrumentar nada, solo escribir la fila. Formato y consulta en
`openspec/metrics/README.md`.

Registrar también **qué palancas estuvieron activas** en el ciclo (`levers` en la fila de tipo
`cycle`). Sin eso la comparación entre ciclos no es atribuible: se vería que un ciclo tardó menos
sin poder decir por qué.

Advertencia honesta sobre este mecanismo: es una regla pasiva y depende de que la recuerde. Por eso
va atada al checkpoint del orquestador entre clústeres, que es un ritual que ya existe, en vez de
ser un paso suelto.

## Lo que NO se recorta para ganar velocidad

- **Mutación obligatoria donde el código es un guard o una frontera de seguridad**; opcional en el
  resto. Las mutaciones son la actividad con mayor rendimiento por minuto medido: encontraron un
  guard verde por coincidencia con dos bugs cancelándose, cinco tests que pasaban por una razón
  distinta a su nombre, un `INSERT` que era no-op silencioso, y un título de 81 caracteres que el
  propio endpoint rechazaba.
- **No escribir tests de integración sin base de datos corriendo.** Se paga el costo entero de
  autoría y se recibe cero señal. Si el stack no está, se declara y se difiere.
- **Un test se marca hecho solo con evidencia ejecutada.** Un test salteado es indistinguible de
  uno que pasa. Con `KB_REQUIRE_INTEGRATION=1` un salteo es un fallo.

## Tooling — gotchas que ya costaron tiempo

- **`gentle-ai review-start` descarta los untracked en silencio.** Hay que pasar
  `--intended-untracked-manifest <path>`, flag que NO figura en `--help`. Sin él el target omite
  todos los archivos nuevos y el receipt miente.
- **`policy_hash` liga los BYTES de la política.** Escribirla y revisarla ANTES de `review-start`;
  editarla después obliga a un lineage nuevo.
- **Antes de `review-start`, el árbol NO debe tener modificaciones ajenas al cambio.** La mitad
  trackeada del target se llena con CUALQUIER archivo modificado, sin importar si pertenece al
  cambio: pasó tres veces con `design.md`/`tasks.md`/un spec, y con `openspec/config.yaml` editado
  por una decisión de proceso. Excluirlos del manifest no alcanza — el manifest solo cubre los
  untracked. Commitear o guardar aparte lo ajeno ANTES de arrancar.
- **Un lineage no se puede re-apuntar** (`review-start` es génesis, exige predecesor vacío) y
  `escalated` es estado **terminal**: no habilita otra corrección ni otra validación acotada.
- **Escribir markdown con backticks nunca desde un string de shell** — el shell los sustituye por
  comandos. Heredoc citado o escritura directa.
- **Revertir una mutación con `cp` desde backup, jamás `git checkout --`**: en un árbol sin
  commitear, checkout destruye trabajo no commiteado junto con la mutación.

## Proceso

- **Push, PR y merge son del usuario.** Los agentes solo commitean.
- Ramificar desde `dev`, nunca desde `main`.
- Conventional commits, subjects en español. **Nunca** `Co-Authored-By` ni atribución de IA.
- `task ci:validate` antes de push: un yml roto corre 0 jobs.
- **Borrar o reemplazar código exige revisar si algún requirement lo nombra normativamente.** El
  typecheck atrapa el import colgado; nada atrapa el MUST colgado. Van cuatro casos.
