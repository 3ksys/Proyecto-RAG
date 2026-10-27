# Tasks — matriz-acceso-retrieval

Carril **Chico**: solo tests, sin migración, sin capability nueva, sin cambio de comportamiento de
producción. Spec delta: `specs/level-access-grants/spec.md`.

## Tareas

- [x] 1. `tests/integration/test_access_matrix_retrieval.py`: escena de 3 áreas × 3 sensibilidades con
  un chunk idéntico por carpeta en pgvector y OpenSearch reales; sujetos con grants no monótonos como
  filas reales; perfil resuelto con `_access_profile`; oráculo literal; igualdad exacta de conjuntos por
  rama (semántica, léxica, fusionada) en modo General, área completa, carpeta y selección multi-entrada.
- [x] 2. Revocación: borrar una fila y verificar que la carpeta desaparece de las dos ramas y que su
  selección pasa a 403.
- [x] 3. `POST /query` con los dos almacenes reales para un Nivel: `sources` exactas y 403 sobre un área
  sin acceso.
- [x] 4. Corregir el docstring de `test_query_endpoint.py`, que afirmaba usar OpenSearch real (usa
  `_FakeSearch`).
- [x] 5. Gates dirigidos: pytest `--no-cov` con `KB_REQUIRE_INTEGRATION=1` (0 salteados); mutación del
  filtro de colección en pgvector (M1) y en OpenSearch (M2), cada una en rojo real y revertida por hash;
  ruff check, ruff format --check, mypy src, lint-imports, `check-spec-citations.py`.
- [x] 6. Delta de spec de `level-access-grants`.
