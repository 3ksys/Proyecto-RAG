# Spec: conversation-sharing-area-level

> **Capability nueva.** Spec completo, no delta. Trazabilidad: §3 "Regla crítica — Compartir
> conversaciones", UC-R3, UC-R4, UC-R5, §5.6 (qué pasa si el receptor cambia de nivel) y §6.2
> contradicción 1 (el label del Figma dice "con el equipo del área" y **pierde** contra este
> documento).
>
> **Producido al archivar `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07).
> Copia literal del delta de origen `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/conversation-sharing-area-level/spec.md`:
> no se reescribio, reordeno ni tradujo nada. Evidencia completa, alcance del review y trabajo
> abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).

## Purpose

Compartir una conversación con otro usuario, exclusivamente cuando coinciden **exactamente** en
Área **y** Nivel. Coincidir en área sola, o en nivel solo, no alcanza.

## Requirements

### Requirement: compartir-exige-coincidencia-exacta-de-area-y-nivel

Una conversación MUST poder compartirse **solo** con usuarios cuya Área **y** Nivel coincidan
exactamente con los de quien comparte. La verificación MUST ejecutarse en el servidor en el
momento de compartir. Compartir MUST estar además gateado por el permiso
`compartir_conversaciones` del Nivel.

Los Admin no tienen Área ni Nivel (§3), así que MUST NOT ser destinatarios ni emisores válidos de
esta operación.

**Los dos conjuntos MUST compararse por separado, no como una igualdad de `level_id`.** Comparar los
ids sería lógicamente equivalente —dos sujetos que coinciden exacto resuelven a la misma fila de
`area_levels` por `UNIQUE (org_id, area_id, level_number)`— y **estrictamente peor de verificar**: una
sola expresión no tiene mitad que quitar, así que ni "relajar el Nivel y conservar el Área" ni su
espejo serían mutaciones expresables, y los dos escenarios de rechazo de abajo compartirían un único
matador. Escritos aparte, cada uno tiene el suyo.

**Este predicado es el ÚNICO que decide quién puede recibir.** MUST NOT complementarse con ninguna
comprobación sobre colecciones: dos sujetos que coinciden exacto son la **misma** fila de
`area_levels`, y `level_area_access` se keyea por `subject_level_id`, así que sus grants son idénticos
**por construcción** y una pregunta por colección no puede negar nada que este predicado acepte
(`conversation-endpoints §compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen`).

**LA CAUSA EXACTA NO VIAJA EN LA RESPUESTA — se resuelve hacia la regla estricta, y esto zanja una
contradicción entre dos specs de este mismo cambio.** El texto original de los escenarios de rechazo
pedía *"un error explícito que identifica la causa (no coincide el Nivel)"*, mientras
`rbac-authorization §forbidden-error-bien-definido` —normativo en este mismo delta— exige que un 403
`MUST NOT` exponer *"detalles internos del usuario, del Área, del Nivel ni del permiso denegado en la
response HTTP"*, y `api/error_handlers.py` lo aplica **globalmente**: reemplaza el `detail` de
cualquier excepción HTTP por la cadena genérica de su status y loggea el original. Gana la regla
estricta, y la resolución es normativa acá para que el próximo que lea este spec no implemente la
fuga:

- el body del 403 MUST ser el genérico (`"Forbidden"`), sin Área, sin número ni alias de Nivel, sin
  nombre de permiso y sin afirmar nada sobre el destinatario;
- el predicado MUST **producir** la causa exacta y distinguir sus cuatro motivos —emisor sin sujeto,
  destinatario sin sujeto, otra Área, otro Nivel—, que MUST quedar registrada en el log del servidor;
- esa distinción MUST verificarse en un test **unitario** sobre el predicado, no sobre el body HTTP.

**Por qué las cuatro causas se distinguen en el log y no se colapsan en una.** "Emisor sin sujeto" es
accionable por quien lee el error y "otra Área" no lo es; colapsarlas deja al operador sin poder
separar una cuenta sin Nivel asignado —el estado normal de una cuenta recién auto-provisionada— de un
rechazo legítimo. Y las dos que **sí** serían un oráculo —el destinatario no existe, o pertenece a
otra organización— MUST compartir el mensaje del destinatario inelegible.

#### Scenario: mismo área y mismo nivel es válido

- **GIVEN** la usuaria A (`Tecnología`, Nivel 1) con `compartir_conversaciones` habilitado
- **AND** el usuario B (`Tecnología`, Nivel 1)
- **WHEN** A comparte una conversación con B
- **THEN** la operación es exitosa
- **AND** B ve la conversación compartida
- _Verificación pytest (integración):_ `test_share_succeeds_for_same_area_and_level`

#### Scenario: mismo área y distinto nivel es rechazado

Mutación nombrada: **quitar el conjunto `level_number` conservando `area_id`** MUST poner este test en
rojo.

- **GIVEN** la usuaria A (`Tecnología`, Nivel 1)
- **AND** el usuario C (`Tecnología`, Nivel 2)
- **WHEN** A intenta compartir con C **vía API directa**
- **THEN** HTTP 403 con el body genérico — el `detail` MUST NOT contener el nombre del Área, el número
  ni el alias del Nivel, ni el nombre del permiso
- **AND** NO falla silenciosamente ni deja la conversación parcialmente compartida
- _Verificación pytest (integración):_ `test_share_rejected_for_same_area_different_level`

#### Scenario: la causa exacta se distingue en el predicado, no en la respuesta

Contraparte del anterior, y **es la mitad que hace falta**: sin ella, la resolución hacia el body
genérico se lee como que la causa se perdió. Un predicado que devolviera el mismo motivo para los
cuatro rechazos pasaría los escenarios de arriba enteros.

- **GIVEN** los cuatro motivos de rechazo: emisor sin sujeto, destinatario sin sujeto, otra Área, otro
  Nivel
- **WHEN** se evalúa el predicado directamente, sin pasar por HTTP
- **THEN** devuelve un motivo distinto para cada uno de los cuatro
- **AND** el motivo de "otra Área" y el de "otro Nivel" no son la misma cadena
- _Verificación pytest (unit):_ `test_relaxing_the_level_conjunct_would_allow_a_different_level`,
  `test_relaxing_the_area_conjunct_would_allow_a_different_area`,
  `test_a_recipient_without_a_subject_is_refused_generically` y
  `test_a_sharer_without_a_subject_is_refused_before_the_recipient_is_read`
  (`tests/unit/test_conversation_share_predicate.py`)

#### Scenario: mismo nivel y distinta área es rechazado

Mutación espejo: **quitar el conjunto `area_id` conservando `level_number`** MUST poner este test en
rojo. Los dos son Nivel 1, así que un predicado que compare sólo el número dejaría a `Marketing` leer
una conversación de `Tecnología`.

- **GIVEN** la usuaria A (`Tecnología`, Nivel 1)
- **AND** la usuaria D (`Marketing`, Nivel 1)
- **WHEN** A intenta compartir con D vía API directa
- **THEN** HTTP 403 con el body genérico
- _Verificación pytest (integración):_ `test_share_rejected_for_same_level_different_area`

#### Scenario: compartir con un Admin es rechazado

- **GIVEN** la usuaria A (`Tecnología`, Nivel 1) y un usuario administrador
- **WHEN** A intenta compartir con el administrador vía API directa
- **THEN** HTTP 403 con el body genérico — un Admin no tiene Área ni Nivel, así que no hay nada que
  coincida, y eso es un rechazo, nunca una exención
- _Verificación pytest (integración):_ `test_share_with_admin_is_rejected`

---

### Requirement: el-buscador-de-destinatarios-filtra-server-side

El buscador de destinatarios del modal de compartir MUST aplicar el filtro `Área = X AND Nivel = Y`
**en el servidor**. MUST NOT devolver el listado completo de usuarios para filtrarlo en el cliente:
la lista de usuarios de otras áreas y niveles MUST NOT viajar al navegador (UC-R3, nota para
desarrollo).

#### Scenario: la respuesta del buscador no contiene usuarios fuera de Área+Nivel

- **GIVEN** una organización con usuarios en 9 áreas × 3 niveles
- **AND** la usuaria A (`Tecnología`, Nivel 1)
- **WHEN** A busca destinatarios con una cadena que matchea usuarios de varias áreas
- **THEN** el payload devuelto contiene **solo** usuarios de `Tecnología` Nivel 1
- **AND** el payload no incluye ningún usuario de otra combinación, ni siquiera marcado como no elegible
- _Verificación pytest (integración):_ `test_share_recipient_search_filters_server_side`

#### Scenario: el frontend no filtra la lista por su cuenta

- **GIVEN** el modal de compartir
- **WHEN** se inspecciona la petición que dispara la búsqueda
- **THEN** lleva `purpose=share_recipients` y **nada más**: el Área y el Nivel del sujeto NO viajan como parámetros, los deriva el servidor de la identidad del caller (`claims.sub`)
- **AND** el componente renderiza la respuesta verbatim, sin aplicar un filtro adicional de elegibilidad
- _Verificación vitest:_ `share modal delegates recipient filtering to the server` (`apps/frontend/tests/unit/lib/api/useUsersDirectory.test.ts:68`) — test EXISTENTE

> El THEN decía antes que la petición "lleva el área y el nivel como parámetros del servidor", y eso describía un diseño **peor** que el implementado: poner el Área y el Nivel en la query string expone el sujeto y lo vuelve manipulable desde el cliente. La implementación los deriva server-side de la identidad del caller, así que el escenario se corrigió contra el código, no al revés.

---

### Requirement: sin-permiso-de-compartir-la-accion-no-existe

Si el Nivel del usuario tiene `compartir_conversaciones` destildado, la acción de compartir MUST
NOT estar disponible en la UI en **ninguna** conversación (UC-R5), y el endpoint MUST rechazar con
403 si se lo invoca por API directa.

#### Scenario: el control de compartir no se renderiza en ninguna conversación

- **GIVEN** un usuario con `compartir_conversaciones` en `false` y varias conversaciones
- **WHEN** se renderizan todas
- **THEN** ninguna expone el control de compartir
- _Verificación vitest:_ `hides the share action in every conversation when the permission is off` (`test_hides_the_share_action_in_every_conversation_when_the_permission_is_off`, `ConversationListItemClient.test.tsx`) (compartido con `level-access-grants`)

#### Scenario: el endpoint de compartir responde 403 sin el permiso

- **GIVEN** el mismo usuario
- **WHEN** invoca el endpoint de compartir por API directa contra un destinatario válido en Área y Nivel
- **THEN** la respuesta es 403
- **AND** no queda ninguna compartición registrada
- _Verificación pytest (integración):_ `test_share_forbidden_when_permission_is_off`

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
- _Verificación pytest:_ `test_snapshot_does_not_grant_new_retrieval_access` (`test_conversation_sharing.py:2251`) — test EXISTENTE; su nombre se conserva porque la propiedad que asevera sobrevive, aunque el modelo deje de ser snapshot
