# ADR-012 — Gestor de paquetes Python: uv

| Campo | Valor |
|-------|-------|
| ID | ADR-012 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El proyecto Python necesita un gestor de dependencias que garantice entornos reproducibles (mismo árbol de dependencias en todas las máquinas de dev y en CI), que sea rápido en el contexto de pipelines de CI donde `pip install` puede ser el cuello de botella, y que sea compatible con el estándar `pyproject.toml` (PEP 517/518).

Las opciones evaluadas: pip + venv + pip-tools, Poetry, PDM, uv.

## Decisión

**uv** (de Astral, los mismos autores de ruff) como gestor de paquetes y entornos virtuales.

`uv` reemplaza pip, virtualenv y pip-tools en una sola herramienta. El lockfile `uv.lock` se commitea al repositorio — garantiza que `uv sync` produce el mismo árbol de dependencias en cualquier máquina. Los comandos de ejecución usan `uv run <comando>` que automáticamente usa el entorno gestionado.

El mismo fabricante que ruff asegura coherencia de toolchain: las integraciones entre `uv` y las herramientas de calidad de código del proyecto (`ruff`, `mypy`, `pytest`) están diseñadas para trabajar juntas.

## Consecuencias

- Resolución e instalación de dependencias extremadamente rápidas (implementado en Rust): `uv sync` en CI es medible en segundos, no en minutos como con pip en proyectos con dependencias pesadas (numpy, scipy, transformers).
- `pyproject.toml` es el único archivo de configuración de dependencias — estándar Python, legible por cualquier herramienta compatible con PEP 517/518. No hay formatos propietarios.
- `uv.lock` commiteado garantiza reproducibilidad completa. Sin lockfile, dos instalaciones en momentos distintos pueden resolver a versiones diferentes de dependencias transitivas.
- `uv` es una herramienta joven: menos años de producción que Poetry. El riesgo es bajo porque Astral tiene una adopción masiva y el `pyproject.toml` es estándar — si fuera necesario migrar a otra herramienta, el archivo de dependencias es portable.

## Alternativas descartadas

### Poetry

Maduro, ampliamente usado, con lockfile (`poetry.lock`), grupos de dependencias y buen soporte de publicación de paquetes. El punto débil principal es la velocidad: la resolución de dependencias de Poetry puede ser notablemente más lenta que uv, especialmente en CI con dependencias grandes. También usa un modelo de resolución propio históricamente diferente al de pip, lo que en el pasado causó incompatibilidades. Descartado: uv lo supera en velocidad sin sacrificar reproducibilidad.

### pip + venv + pip-tools

La combinación clásica: pip para instalar, venv para aislar, pip-tools para generar lockfiles (`requirements.txt` + `requirements-dev.txt`). Funciona, pero es verboso (tres herramientas separadas), los lockfiles son archivos planos sin información de árbol, y la velocidad de pip en CI con dependencias pesadas puede ser un problema. Sin grupos de dependencias declarativos (`dev`, `test`). Rechazado para un proyecto serio que necesita reproducibilidad y velocidad.

### PDM

Alternativa moderna similar a Poetry, también compatible con PEP 517/518 y con lockfile. Técnicamente válido, pero con una comunidad más pequeña que Poetry y significativamente menor que uv en adopción reciente. Sin ventaja concreta que justifique elegirlo sobre uv.
