# Delta for support-agent-answer-experience

Base: `openspec/specs/support-agent-answer-experience/spec.md`. Fuente: `proposal.md` §Capabilities
("el MUST NOT red pasa a MUST persistir; `test_thumb_click_makes_no_network_request` se reemplaza"),
`design.md` D6 y D9. Decisiones: Engram #3137 (voto cambiable y borrable, comentario opcional sólo en
`down`, `up` borra el comentario) y #3141 (sin pulgares en turnos fallidos).

**Notas no normativas que quedan rancias, para el archivado:** la fila "Decisión 7 (el feedback es
solo visual en #2a, sin persistencia)" de *Metadatos heredados*, la viñeta de *Nota de testing* que
pide verificar "la ausencia de red … en el click de feedback", y la pregunta abierta 1 ("El feedback
no se persiste") quedan resueltas por este cambio.

## MODIFIED Requirements

### Requirement: feedback-confirmation-is-an-announced-live-region-not-a-tooltip

Al hacer click en thumb-up o thumb-down MUST aparecer una confirmación con `role="status"` y el
copy verbatim "Gracias, tu feedback nos ayuda a mejorar las respuestas" (visual de `Rich
Tooltip`, tokens `bg-accent`/`text-accent-foreground` ya existentes) — MUST NOT implementarse
con la primitiva `Plain Tooltip`: MUST NOT requerir hover/foco para permanecer visible y MUST
NOT cerrarse por blur. El click MUST persistir el voto con **exactamente una** request
`PUT /conversations/{id}/messages/{mid}/feedback` a través de `useAnswerFeedback`
(`chat-query §use-answer-feedback-persiste-el-voto-desde-lib-api`); el componente MUST NOT llamar a
la red por su cuenta. Si el `PUT` falla, la confirmación MUST retirarse junto con el voto optimista.
(Previously: "El feedback es únicamente visual en este lote (sin persistencia): el click MUST NOT
disparar ninguna llamada de red", verificado por `test_thumb_click_makes_no_network_request`.)

#### Scenario: click en un thumb muestra la confirmación anunciada

- **GIVEN** un control thumb-up o thumb-down
- **WHEN** el usuario hace click
- **THEN** aparece un elemento `role="status"` con el copy exacto de confirmación
- _Verificación vitest:_ `test_thumb_click_shows_role_status_confirmation_with_captured_copy`

#### Scenario: la confirmación persiste al perder el foco

- **GIVEN** la confirmación visible tras un click
- **WHEN** el foco se mueve a otro elemento de la página
- **THEN** la confirmación sigue en el DOM (no se comporta como un tooltip)
- _Verificación vitest:_ `test_feedback_confirmation_persists_after_blur_unlike_a_tooltip`

#### Scenario: el click de feedback envía exactamente un PUT con el voto

- **GIVEN** un turno respondido con `message_id = "m-1"` en la conversación `c-1`, y un spy sobre la red
- **WHEN** el usuario hace click en thumb-up
- **THEN** se emite exactamente una request `PUT /conversations/c-1/messages/m-1/feedback` con body `{value: "up"}`, y ninguna otra request
- _Verificación vitest:_ `test_thumb_click_sends_exactly_one_feedback_put` — **a crear**; **reemplaza** a `test_thumb_click_makes_no_network_request`, que MUST borrarse en el mismo commit (afirma la conducta que este cambio revierte)

#### Scenario: un PUT fallido retira la confirmación

- **GIVEN** un `PUT` de feedback que responde 404
- **WHEN** el usuario hace click en thumb-down
- **THEN** la confirmación no queda en el DOM y el pulgar no queda marcado
- _Verificación vitest:_ `test_feedback_confirmation_is_withdrawn_when_the_put_fails` — **a crear**

> **Interacción con el invariante de un único `role="status"`, descubierta al cablear.** Esta
> confirmación y el `Spinner` de la fila «Procesando» de `ChatPanel` (ver `spinner-durante-loading`
> en `chat-query`) SÍ pueden coexistir una vez que un mensaje ya respondido con feedback convive con
> una pregunta de seguimiento en curso. Se resolvió con la prop aditiva `suppressConfirmation?` en
> `AnswerFeedbackControls`, que oculta solo la confirmación y deja los controles de pulgar/info
> interactivos; `ChatPanel` la pasa como `queryPhase === "processing"`. El test de integración
> `test_feedback_confirmation_and_processing_spinner_together_never_exceed_one_role_status`
> prueba la composición completa — algo que ningún test unitario de los componentes por separado
> podía ver. Con streaming la fase `processing` dura hasta el terminal, también cuando ya se ve
> texto parcial.

## ADDED Requirements

### Requirement: el-voto-se-cambia-se-borra-y-admite-comentario-en-down

Los pulgares de un turno MUST reflejar el voto persistido (`turn.feedback`). Click en el pulgar no
marcado MUST cambiar el voto a ése (`up` → `down` o viceversa); click en el pulgar ya marcado MUST
borrar el voto (`value: null`). Con `down` marcado, la UI MUST ofrecer un campo de comentario
opcional (primitiva `TextField`, a lo sumo 1000 caracteres) cuyo envío persiste
`{value: "down", comment}`; el campo MUST NOT ofrecerse con `up` ni sin voto. Pasar a `up` MUST
dejar de mostrar el comentario previo, porque el servidor lo borra.

#### Scenario: click en el pulgar marcado borra el voto

- **GIVEN** un turno con `feedback: {value: "up", comment: null}`
- **WHEN** el usuario hace click en thumb-up
- **THEN** se envía `{value: null}` y ningún pulgar queda marcado
- _Verificación vitest:_ `test_clicking_the_active_thumb_clears_the_vote` — **a crear**

#### Scenario: down ofrece el comentario y up lo retira

- **GIVEN** un turno sin voto
- **WHEN** el usuario marca `down`, escribe "faltó el paso 3" y lo envía, y luego marca `up`
- **THEN** el primer envío es `{value: "down", comment: "faltó el paso 3"}`; tras marcar `up` se envía `{value: "up"}` y el campo de comentario ya no está en el DOM
- _Verificación vitest:_ `test_down_offers_an_optional_comment_and_up_removes_it` — **a crear**

#### Scenario: un comentario de más de 1000 caracteres no se envía

- **GIVEN** `down` marcado y el campo de comentario con 1001 caracteres
- **WHEN** el usuario intenta enviarlo
- **THEN** el envío está deshabilitado y no hay `PUT`
- _Verificación vitest:_ `test_feedback_comment_over_1000_chars_cannot_be_sent` — **a crear**

### Requirement: un-turno-fallido-no-ofrece-pulgares

Un turno con `answer === null` (`chat-query §null-answer-turn-renders-retry-affordance`) MUST NOT
renderizar los controles thumb-up ni thumb-down: el servidor no acepta votos sobre un turno fallido
(`answer-feedback §un-turno-no-votable-responde-404-indistinguible`). Un turno oculto tampoco MUST
ofrecerlos. Mientras la respuesta se está streameando, los pulgares MUST NOT ofrecerse hasta `final`
(el turno aún no tiene `message_id` canónico).

#### Scenario: los turnos fallidos, ocultos y en vuelo no tienen pulgares

- **GIVEN** un historial con un turno respondido, uno con `answer: null`, uno `hidden: true` y una respuesta en streaming
- **WHEN** se renderiza
- **THEN** sólo el turno respondido tiene controles con nombre accesible "Marcar como útil" y "Marcar como no relevante"
- _Verificación vitest:_ `test_vote_buttons_are_hidden_on_failed_hidden_and_streaming_turns` — **a crear**
