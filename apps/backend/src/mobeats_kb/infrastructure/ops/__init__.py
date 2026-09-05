"""Entrypoints OPERATIVOS — se corren como Job de K8s, no como parte de la app.

Un modulo vive aca cuando lo ejecuta un operador (o el CI en su nombre) contra
un entorno desplegado, y no lo importa ningun camino de request. Viven dentro de
``src/`` y no en ``apps/backend/scripts/`` por dos razones concretas:

1. El contexto de build de la imagen es ``apps/backend/`` y el ``Dockerfile``
   copia ``src/`` entero, asi que un modulo de aca YA viaja en la imagen de la
   api. ``scripts/`` no: se copia archivo por archivo, a mano.
2. ``pythonpath = ["src"]`` en ``pyproject.toml`` hace que estos modulos sean
   importables por los tests. Un script suelto en ``scripts/`` solo se puede
   testear por ``subprocess``, que es lo que hace que sus funciones puras
   queden sin cobertura.

Precedente del mismo shape: ``identity_preflight``, que el Job de migracion
corre con ``python -m``.
"""
