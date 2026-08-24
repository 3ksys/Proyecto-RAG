# Delta for conversation-endpoints

> Trazabilidad: `design.md` D10, §7 S3b, R11. `bare-chat-resumes-latest-conversation`
> (`chat-query`) se verificó y no se toca: depende de `GET /projects/{project_id}/conversations`,
> sin cambios de contrato en este archivo.

## ADDED Requirements

### Requirement: compartir-conversacion-copia-verificando-acceso-del-destinatario-a-la-collection

`POST /projects/{project_id}/conversations/{conversation_id}/share` MUST autorizar con
`Action.READ` sobre la conversación propia del llamante, y MUST recibir un `recipient_user_id`.
Antes de crear la copia, el endpoint MUST verificar que `project_id` esté en el conjunto efectivo
de collections del destinatario (resuelto vía `identity-provisioning`); si no lo está, MUST
rechazar con 403 y **no insertar ninguna fila**. Esta comprobación es de autorización, no de forma:
la FK `(project_id, org_id)` se satisface con cualquier proyecto del org, así que sin ella compartir
sería una escalada de privilegio silenciosa (R11).

Al éxito: MUST crear una conversación nueva con `owner_user_id` = destinatario,
`shared_by_user_id` = dueño original, `title` verbatim, y todos los turnos existentes copiados
preservando `turn_index` (ver `compartir-copia-preserva-la-secuencia-de-turn-index-sin-reusar-el-writer-normal`
en `conversation-persistence`). MUST responder HTTP 201 con el `id` de la copia. El original MUST
NOT modificarse.

#### Scenario: compartir a un destinatario con acceso a la collection crea la copia

- **GIVEN** una conversación propia de A en `proj-1`, y B con grant efectivo sobre `proj-1`
- **WHEN** A comparte con B
- **THEN** HTTP 201, existe una copia con `owner_user_id = B`, `shared_by_user_id = A`
- **AND** la conversación original de A no cambió
- _Verificación pytest (integración):_ `test_share_conversation_with_recipient_having_project_access_creates_copy`

#### Scenario: compartir a un destinatario sin acceso a la collection es rechazado y no inserta nada

- **GIVEN** una conversación propia de A en `proj-1`, y B **sin** `proj-1` en su conjunto efectivo
- **WHEN** A intenta compartir con B
- **THEN** HTTP 403
- **AND** cero filas nuevas en `conversations` y `conversation_messages`
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación):_ `test_share_conversation_to_recipient_without_project_access_rejected_and_writes_nothing`

#### Scenario: el destinatario puede continuar su copia sin afectar el original

- **GIVEN** una copia recién compartida a B
- **WHEN** B hace `POST /query` con el `conversation_id` de la copia
- **THEN** el turno nuevo se agrega a la copia de B
- **AND** la conversación original de A no gana ningún turno
- _Verificación pytest:_ `test_recipient_can_continue_shared_copy_without_affecting_original`

#### Scenario: compartir una conversación ajena responde 404, no 403

- **GIVEN** dos personas de la misma org, y una conversación del dueño B
- **WHEN** A intenta compartir el `conversation_id` de B
- **THEN** HTTP 404 (invisible bajo RLS, mismo criterio que
  `conversacion-invisible-por-rls-responde-404-no-403`)
- _Verificación pytest:_ `test_share_foreign_conversation_returns_404`
