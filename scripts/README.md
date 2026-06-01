# scripts/ — Scripts auxiliares

Scripts de soporte para verificación de cluster, bootstrap del entorno, y utilidades de desarrollo.

## Convención

Los scripts deben ser compatibles con Windows (PowerShell o Git Bash) y Linux/Mac.
Preferir scripts en shell (`.sh`) con comentarios claros sobre cada paso.

## Scripts planificados

- `verify-cluster.sh` — verifica que el cluster local está activo y accesible
- `bootstrap-namespaces.sh` — crea los namespaces de forma idempotente
