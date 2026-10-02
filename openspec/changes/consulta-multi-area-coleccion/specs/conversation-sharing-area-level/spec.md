# Delta for conversation-sharing-area-level

Base: `openspec/specs/conversation-sharing-area-level/spec.md`. Cambio: `consulta-multi-area-coleccion`
(carril Grande). Trazabilidad: §5.6
(`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:313-322`), que pide elegir
explícitamente entre **revocación retroactiva** y **snapshot**. Decisión del usuario (2026-10-02,
alcance agrupado + Q1): **retroactiva**, en toda conversación, propia y recibida.

**Qué pierde el usuario que hoy tiene.** El receptor de una conversación compartida pierde la
garantía de snapshot: si después de compartir cambia de Nivel o su Nivel pierde una carpeta, los
turnos que citan esa carpeta se le ocultan con aviso, y si no le queda ninguno visible la
conversación entera se le bloquea.

- **REMOVED** `compartir-es-snapshot-y-el-riesgo-esta-aceptado` (era la contradicción C1 de la
  propuesta: *"MUST NOT implementarse revocación retroactiva en este ciclo"*).
- **ADDED** `una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura`.

`compartir-exige-coincidencia-exacta-de-area-y-nivel` **no cambia**. Su párrafo *"MUST NOT
complementarse con ninguna comprobación sobre colecciones"* sigue siendo cierto **en el momento de
compartir**: la revocación retroactiva no decide quién puede recibir, decide qué ve el receptor en
cada lectura posterior.

## ADDED Requirements

### Requirement: una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura

El permiso de compartir MUST evaluarse **al compartir**
(`§compartir-exige-coincidencia-exacta-de-area-y-nivel`), y el **contenido** de una conversación ya
compartida MUST re-evaluarse en **cada lectura** contra el acceso ACTUAL del receptor, con la regla
única de `conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`:
los turnos cuyas citas vienen de alguna carpeta que el receptor ya no puede leer se ocultan con el
aviso "Contenido no disponible con tu acceso actual"; si no le queda ninguno visible, la conversación
entera queda bloqueada con ese mensaje. Esto MUST valer aunque el receptor cambie de Área o de Nivel,
o su Nivel pierda carpetas, después de compartir.

La copia compartida MUST NOT conceder ningún acceso de retrieval: una consulta nueva o una repregunta
del receptor se autorizan contra sus grants actuales
(`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`), nunca contra lo que el
emisor podía ver.

Ocultar no es borrar: si el receptor recupera el acceso, la lectura siguiente MUST volver a mostrar el
turno. El emisor conserva su original intacto y la regla se le aplica igual a él.

#### Scenario: el receptor deja de ver los turnos de una carpeta que su nuevo Nivel no habilita

- **GIVEN** una conversación compartida de A a B, ambos `Tecnología` Nivel 1 con `P` y `C`, con un
  turno que cita `Tecnología/P` y otro que cita `Tecnología/C`
- **WHEN** un Admin mueve a B al Nivel 2, que en `Tecnología` sólo habilita `P`
- **AND** B abre la conversación compartida
- **THEN** HTTP 200, el turno de `P` viene completo, el de `C` viene con `hidden: true`, y
  `access_state == "partial"`
- _Verificación pytest (integración, Postgres real, frontera de seguridad — cubierta también por
  mutación; requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_shared_conversation_hides_turns_after_recipient_level_change` — **reapuntado** desde
  `test_shared_conversation_survives_recipient_level_change`, cuya aserción se invierte

#### Scenario: sin ningún turno visible, la compartida queda bloqueada para el receptor

- **GIVEN** la misma conversación con un único turno, que cita `Tecnología/C`
- **WHEN** B pierde `(Tecnología, C)` y abre la compartida
- **THEN** HTTP 200 con `access_state == "blocked"` y ningún contenido de turno
- **AND** en `GET /conversations` de B la copia sigue listada con su título original y
  `access_state == "blocked"` (el cliente le agrega `(Conversación no disponible)`)
- **AND** el original de A sigue completo para A, que conserva `(Tecnología, C)`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_shared_conversation_with_no_visible_turn_is_blocked_for_the_recipient_only`

#### Scenario: la copia no reabre el acceso al material

- **GIVEN** el mismo B, ahora sin acceso `C` en `Tecnología`
- **WHEN** B hace una consulta **nueva** con `[Tecnología:toda]`
- **THEN** el resultado no contiene chunks `C`
- _Verificación pytest:_ `test_snapshot_does_not_grant_new_retrieval_access` (`test_conversation_sharing.py:1807`) — test EXISTENTE; su nombre se conserva porque la propiedad que asevera sobrevive, aunque el modelo deje de ser snapshot

## REMOVED Requirements

### Requirement: compartir-es-snapshot-y-el-riesgo-esta-aceptado

(Reason: decisión del usuario del 2026-10-02 sobre §5.6: revocación **retroactiva** en cada lectura,
en toda conversación (Q1). El requirement decía *"Una conversación ya compartida MUST permanecer
accesible para el receptor aunque después cambie de Área o de Nivel… MUST NOT implementarse
revocación retroactiva en este ciclo"*, y su riesgo aceptado —material `Confidencial` persistiendo en
el historial de un receptor que ya no podría consultarlo— es justamente lo que este cambio cierra.)
(Migration: lo reemplaza `una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura`
(ADDED arriba), sobre la regla de `conversation-endpoints
§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`.
`test_shared_conversation_survives_recipient_level_change` se reapunta a
`test_shared_conversation_hides_turns_after_recipient_level_change` con la aserción invertida;
`test_snapshot_does_not_grant_new_retrieval_access` se conserva. Citas a actualizar en el mismo
commit: `conversation-endpoints §compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen`
(reescrito en este cambio), `apps/backend/src/mobeats_kb/api/routers/conversations.py:823`,
`apps/backend/tests/integration/test_conversation_sharing.py:1120` y `:1669`.)
