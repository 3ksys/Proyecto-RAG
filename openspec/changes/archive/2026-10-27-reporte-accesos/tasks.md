# Tasks — reporte-accesos

Carril **Medio**: capability nueva de operación (`access-report`), de solo lectura, sin migración, sin
cambio de auth ni de RLS, sin cambio de comportamiento de producción. Spec delta:
`specs/access-report/spec.md`.

## Tareas

- [x] 1. Núcleo puro `infrastructure/ops/access_report/core.py`: filas planas a modelo de reporte,
  resolución con `resolve_access` (filas de Nivel, filas Admin, unión para Admin con Nivel; solo
  colecciones clasificadas), `docs` = fuentes indexadas, cuatro observaciones objetivas, orden
  determinístico, sin campo de email. Tests unitarios primero.
- [x] 2. Renderers `render.py`: `text` en español neutro con la compactación "P en todas las áreas", y
  `json` sin compactar.
- [x] 3. Loader `loader.py`: rol de la app, `SET TRANSACTION READ ONLY`, solo `app.current_org_id`,
  filtro `org_id` explícito, `rollback` siempre; la consulta de usuarios no selecciona `email`.
- [x] 4. CLI `cli.py` + `__main__.py`: `--org-id` UUID obligatorio, `--format text|json`, exit 1 si la
  org no tiene áreas.
- [x] 5. Integración contra Postgres real bajo `mobeats_app`: escena de 2 áreas con oráculo literal,
  sin emails en la salida, transacción que rechaza escrituras, org sin áreas, políticas sin eje de
  usuario, y el comando `python -m` del runbook con `APP_DATABASE_URL`.
- [x] 6. Gates dirigidos: pytest `--no-cov` con `KB_REQUIRE_INTEGRATION=1` (0 salteados); mutación M1
  (el loader ignora las filas Admin) y M2 (cuenta todas las fuentes en vez de las `completed`), cada una
  en rojo real (rc=1) y revertida por hash; ruff check, ruff format --check, mypy src, lint-imports,
  `check-spec-citations.py`, `task ci:validate`.
- [x] 7. Runbook: sección "Reporte de accesos" en `docs/setup/admin-content-grants-runbook.md`.
- [x] 8. `docs/planning/pendientes.md` S-01: la herramienta de la parte B existe; queda compartir el
  reporte con Tekiio.
