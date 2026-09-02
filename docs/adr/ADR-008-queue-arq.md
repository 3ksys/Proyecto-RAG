# ADR-008 — Cola de tareas: Arq

| Campo | Valor |
|-------|-------|
| ID | ADR-008 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

Las operaciones costosas de la plataforma — ingesta de documentos, vectorización de chunks, generación de documentos — deben procesarse de forma asíncrona con retry automático, dead-letter queue y visibilidad del estado del job. Sin una cola, estos procesos bloquearían el request HTTP y cualquier fallo reiniciaría el trabajo desde cero.

La arquitectura v0.1.0 nombraba **BullMQ** (con Redis como broker) como sistema de cola. BullMQ es una solución madura, con dead-letter nativa, reintentos configurables por job, y buena visibilidad de jobs. Sin embargo, BullMQ es exclusivamente Node.js — incompatible con la decisión de usar Python como único lenguaje del backend (ADR-001).

AD-008 del roadmap fue marcado como bloqueante para B3+.

## Decisión

**Arq** como sistema de cola de tareas. Arq es una librería Python asyncio-native, con Redis como broker, diseñada para integrarse naturalmente con aplicaciones FastAPI/asyncio.

Celery queda documentado como **fallback explícito** si Arq presenta limitaciones concretas en B3 (por ejemplo, routing complejo hacia múltiples workers especializados, necesidad de brokers alternativos a Redis, o requerimientos de DLQ más sofisticados).

La decisión se revisará al implementar el primer worker real en B3. Si Arq cubre los casos de uso con la complejidad esperada, se mantiene. Si aparece una limitación bloqueante, se migra a Celery con cambios localizados al adaptador (el `QueuePort` garantiza que el use case no se entera).

## Consecuencias

- Arq es async-native (asyncio): los workers son coroutines, se integran sin thread pools en el mismo runtime que FastAPI. La alternativa síncrona (Celery por defecto) requiere gevent o threads para ser compatible con código async.
- Redis es el broker de Arq — el mismo Redis que gestiona la blacklist JWT (ADR-002) y el cache. Un servicio menos en el stack.

  > **2026-08-24 (ADR-038):** la mención de la **blacklist JWT** de arriba es histórica — esa
  > blacklist fue retirada (Google no emite `jti`; la revocación vive en
  > `users.status`/`users.tokens_valid_from`). El argumento de esta línea **sigue en pie**: el
  > broker de Arq y el cache siguen compartiendo el mismo Valkey, así que sigue siendo un
  > servicio menos en el stack. La decisión de este ADR (Arq) no se toca.
- El `QueuePort` abstrae Arq del dominio: el use case llama a `queue_port.enqueue(job)` sin saber que atrás hay Arq. Si en el futuro se migra a Celery o a cualquier otro sistema, el cambio es local al adaptador `ArqAdapter`.
- El ecosistema de Arq es más pequeño que el de Celery: menos integraciones pre-hechas, menos documentación de casos edge. Mitigado: el `QueuePort` hace que este riesgo esté contenido al adaptador.
- Dead-letter queue (DLQ) no es first-class en Arq como lo era en BullMQ: se implementa en el `ArqAdapter` con retry configurable y una cola de fallidos separada. Más código a mantener, pero la lógica está encapsulada.

## Alternativas descartadas

### BullMQ

BullMQ tiene dead-letter nativa, reintentos por job configurables con backoff exponencial, y es la opción más madura para Redis-backed queues. Sin embargo, es exclusivamente Node.js — adoptar BullMQ en un backend Python requeriría correr un proceso Node.js separado como "queue manager", fragmentar la codebase y añadir serialización cross-process. Descartado por incompatibilidad con ADR-001.

### Celery

Celery es el sistema de cola de referencia en Python: ecosistema maduro, soporte para múltiples brokers (Redis, RabbitMQ, SQS), routing sofisticado, DLQ, periodic tasks, y años de producción. El punto débil en este contexto es que Celery fue diseñado con un modelo síncrono: correr tareas async de primera clase requiere adapters adicionales (gevent, eventlet, o el modo `asyncio` que aún es experimental). Arq, al ser async-native, encaja mejor con el stack FastAPI. Celery queda como fallback explícito si Arq se queda corto.

### RQ (Redis Queue)

Similar a Arq en simplicidad, pero síncrono por diseño. No encaja con un stack async-first. Descartado.

### Dramatiq

Alternativa interesante: más feature-rich que Arq, soporte de middleware, mejor DLQ. Sin embargo, Arq tiene mejor integración con asyncio y es más simple de operar. Con el `QueuePort` como abstracción, migrar a Dramatiq en el futuro sería un cambio local al adaptador si hiciera falta.
