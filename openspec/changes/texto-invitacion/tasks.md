# Tasks — texto-invitacion

Carril **Chico**: cambio de copy, sin migración, sin capability nueva, sin auth/RLS. Decisión de
producto del 2026-10-27. Spec delta: `specs/user-invitations/spec.md`.

## Tareas

- [x] 1. `invitation_message.py`: asunto y cuerpo nuevos, saludo `Hola:`, HTML de cuatro `<p>`, sin
  `inviter_name` ni `_FALLBACK_INVITER`.
- [x] 2. Quitar el parámetro `inviter_name` de `send_claimed_invitation` y de las dos rutas de
  `routers/users.py` (`POST /users` y reenvío), y eliminar `actor_display_name` y `_ACTOR_NAME_SQL`
  (único consumidor: este mensaje). El orden de las sentencias restantes dentro de la transacción no cambia.
- [x] 3. Tests: texto exacto (asunto, texto, HTML), `Hola:` para `""` y `" \t "`, recorte, escape de
  nombre y de URL hostiles; fixtures de `test_ses_invitation_mailer.py` y
  `test_invitation_mailer_composition.py`; aserción de `test_users_invitation.py`.
- [x] 4. Gates dirigidos: pytest `--no-cov` (con `KB_REQUIRE_INTEGRATION=1`), ruff check, ruff format
  --check, mypy src; mutación del escape (nombre y link) en rojo real.
- [x] 5. Delta de spec de `user-invitations`.
