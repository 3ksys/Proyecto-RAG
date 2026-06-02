# ADR-003 — Schema de configuración por tipo de fuente: JSON Schema

| Campo | Valor |
|-------|-------|
| ID | ADR-003 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El endpoint `POST /projects/{id}/sources` recibe un campo `config` cuyo contenido varía completamente según el `type` de la fuente: una fuente `google_drive` necesita credenciales OAuth y folder IDs; una fuente `openproject` necesita URL de instancia y API key; una fuente `transcript` necesita el path al archivo; una fuente `video` necesita URL y timestamps opcionales.

Sin un contrato explícito por tipo, el `config` es un JSON arbitrario que el sistema solo puede validar en runtime, cuando el worker intenta procesar el job. Los errores de configuración (campos faltantes, tipos incorrectos) se descubren tarde, producen jobs fallidos difíciles de diagnosticar y no tienen documentación machine-readable.

AD-003 del roadmap fue marcado como prioridad media pero bloqueante para B3 (implementación de conectores).

## Decisión

Definir un **JSON Schema por cada `source.type`**, versionado en el repositorio. La validación ocurre en la capa de API usando Pydantic con `discriminator` sobre el campo `type`.

El mecanismo concreto:

1. Pydantic define un union discriminado: `SourceConfig = Annotated[GoogleDriveConfig | OpenProjectConfig | TranscriptConfig | VideoConfig, Field(discriminator="type")]`. Cada variante es un modelo Pydantic con campos tipados y validaciones propias.
2. FastAPI serializa automáticamente los modelos Pydantic a JSON Schema y los incorpora en la especificación OpenAPI. El frontend puede saber qué campos pedir según el `type` seleccionado sin documentación manual.
3. Los schemas se versionan en `apps/backend/src/mobeats_kb/api/schemas/` al lado del código que los usa. Un nuevo conector (`source.type` nuevo) agrega su schema sin modificar los existentes.

## Consecuencias

- Un `config` mal formado (campo faltante, tipo incorrecto) produce un error 422 con detalles de validación antes de que se encole nada. Los errores se detectan en el borde del sistema, no en los workers.
- La OpenAPI generada incluye los schemas discriminados: el frontend tiene documentación automática de qué campos requiere cada tipo de fuente.
- Agregar un conector nuevo es localizado: un modelo Pydantic nuevo, un schema nuevo, un adaptador nuevo. No hay lógica centralizada que modificar.
- Los schemas son interoperables (JSON Schema es estándar): pueden usarse para validación en otros clientes, en tests de contrato, o en herramientas de documentación externas.
- Overhead de mantenimiento: cada conector tiene que mantener su schema en sync con su implementación. Mitigado porque viven en el mismo módulo y los tests de integración validan el comportamiento end-to-end.

## Alternativas descartadas

### `config` libre (dict sin validar)

Máximo acoplamiento implícito: los conectores dependen de que quien llama al endpoint conozca los campos correctos de memoria. Los errores se manifiestan como jobs fallidos en la cola, no como errores 422 en el request. Genera tickets de soporte difíciles de diagnosticar. Rechazado.

### Una sola clase Pydantic con todos los campos opcionales

Un modelo único con `google_drive_folder_id: str | None`, `openproject_url: str | None`, etc. Pierde la validación por tipo: un request para una fuente de video podría incluir un `google_drive_folder_id` sin que el sistema lo detecte como error. La documentación OpenAPI generada es confusa (todos los campos aparecen como opcionales para todos los tipos). Rechazado.

### Discriminated unions de Pydantic sin exponer JSON Schema

Válido internamente para la validación, pero el JSON Schema de cada variante no se expone en la OpenAPI. El frontend necesita documentación manual para saber qué campos enviar por tipo. La combinación elegida (Pydantic discriminated union + exposición de JSON Schema en OpenAPI) captura ambos beneficios: validación automática + documentación automática.
