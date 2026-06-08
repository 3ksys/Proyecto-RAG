"""Test de pureza OTel — enforces AD-B7-3 boundary.

Walks the AST of all modules under mobeats_kb.rag, mobeats_kb.application,
mobeats_kb.ports and mobeats_kb.domain and asserts that none import
opentelemetry.sdk or opentelemetry.exporter (which are infrastructure concerns).

opentelemetry.trace and opentelemetry.context are ALLOWED (cross-cutting API,
no-op without a registered provider, AD-B7-1).

Por qué no import-linter: con include_external_packages=true, los contratos
forbidden de import-linter solo aceptan nombres top-level — subpaquetes como
opentelemetry.exporter son inválidos (aborta con error). Y forbidear el
top-level opentelemetry completo rompería AD-B7-1. La solución es este
test de pureza custom (design §0.2).
"""

from __future__ import annotations

import ast
import pathlib
import textwrap

# Raíz del paquete fuente
_SRC = pathlib.Path(__file__).parent.parent.parent / "src" / "mobeats_kb"

# Capas puras: rag, application, ports, domain
_PURE_PACKAGES = ["rag", "application", "ports", "domain"]

# Módulos/sub-paquetes prohibidos (nunca deben aparecer como importaciones)
_FORBIDDEN_PREFIXES = ("opentelemetry.sdk", "opentelemetry.exporter")

# Módulos permitidos de OTel (cross-cutting API — no-op sin provider)
_ALLOWED_OTEL_PREFIXES = ("opentelemetry.trace", "opentelemetry.context")


def _collect_pure_py_files() -> list[pathlib.Path]:
    """Devuelve todos los .py de las capas puras."""
    files: list[pathlib.Path] = []
    for pkg in _PURE_PACKAGES:
        pkg_dir = _SRC / pkg
        if pkg_dir.exists():
            files.extend(pkg_dir.rglob("*.py"))
    return files


def _extract_imported_modules(source: str) -> list[str]:
    """AST-walk: devuelve todos los módulos/nombres importados.

    Para ``import X.Y.Z`` registra "X.Y.Z".
    Para ``from X import a, b`` registra "X" Y TAMBIÉN "X.a", "X.b" —
    esto cierra la brecha de evasión donde ``from opentelemetry import sdk``
    registraría solo "opentelemetry" (no prohibido) pero ``sdk`` quedaría
    sin chequear.  Con el registro de "opentelemetry.sdk" la comparación
    contra los prefijos prohibidos lo detecta (AD-B7-3).
    Los imports relativos (node.level > 0) se omiten porque no tienen
    módulo absoluto y nunca importan opentelemetry desde capas puras.
    """
    tree = ast.parse(source)
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            # Ignorar imports relativos (from . import X, from .. import Y)
            if node.module and not node.level:
                modules.append(node.module)
                # Registrar también cada alias calificado para cerrar la brecha
                # de evasión: ``from opentelemetry import sdk`` → "opentelemetry.sdk"
                for alias in node.names:
                    modules.append(f"{node.module}.{alias.name}")
    return modules


def _check_file_purity(path: pathlib.Path) -> list[str]:
    """Devuelve lista de importaciones prohibidas encontradas en el archivo."""
    source = path.read_text(encoding="utf-8")
    violations: list[str] = []
    for module in _extract_imported_modules(source):
        for forbidden in _FORBIDDEN_PREFIXES:
            if module == forbidden or module.startswith(forbidden + "."):
                violations.append(module)
    return violations


class TestOtelPurity:
    """AD-B7-3: las capas puras NUNCA importan opentelemetry.sdk ni opentelemetry.exporter."""

    def test_rag_layers_do_not_import_otel_sdk(self) -> None:
        """Ningún módulo en rag/application/ports/domain importa opentelemetry.sdk
        ni opentelemetry.exporter.  opentelemetry.trace está permitido (AD-B7-1)."""
        files = _collect_pure_py_files()
        assert files, "No se encontraron archivos en las capas puras — ¿ruta incorrecta?"

        all_violations: dict[str, list[str]] = {}
        for f in files:
            violations = _check_file_purity(f)
            if violations:
                all_violations[str(f)] = violations

        assert not all_violations, (
            "Módulos de capas puras con imports prohibidos de OTel SDK/exporter:\n"
            + "\n".join(f"  {path}: {imports}" for path, imports in all_violations.items())
        )

    def test_rag_layers_otel_trace_is_allowed(self) -> None:
        """Un archivo con 'from opentelemetry import trace' NO es detectado
        como violación — opentelemetry.trace es la API cross-cutting permitida."""
        source = textwrap.dedent(
            """\
            from opentelemetry import trace

            _tracer = trace.get_tracer(__name__)
            """
        )
        modules = _extract_imported_modules(source)
        # "opentelemetry" es el módulo en from opentelemetry import trace
        # No debe ser detectado como forbiden (opentelemetry.sdk / opentelemetry.exporter)
        violations = [
            m for m in modules if any(m == f or m.startswith(f + ".") for f in _FORBIDDEN_PREFIXES)
        ]
        assert not violations, (
            f"opentelemetry.trace NO debe ser una violación. "
            f"Módulos detectados: {modules}, violaciones: {violations}"
        )

    def test_purity_fails_if_rag_imports_otel_sdk(self) -> None:
        """Test adversarial: si un archivo tiene 'import opentelemetry.sdk.trace',
        el AST-walk lo DETECTA como violación (red de seguridad AD-B7-3)."""
        forbidden_source = textwrap.dedent(
            """\
            import opentelemetry.sdk.trace
            from opentelemetry.exporter.otlp.proto.grpc import trace_exporter

            # código prohibido en capas puras
            """
        )
        modules = _extract_imported_modules(forbidden_source)
        violations = [
            m for m in modules if any(m == f or m.startswith(f + ".") for f in _FORBIDDEN_PREFIXES)
        ]
        assert violations, (
            "El test adversarial DEBE detectar 'opentelemetry.sdk.trace' y "
            "'opentelemetry.exporter.*' como violaciones. "
            f"Módulos encontrados: {modules}"
        )
        assert "opentelemetry.sdk.trace" in violations
        assert any("opentelemetry.exporter" in v for v in violations)

    def test_purity_catches_from_opentelemetry_import_sdk_evasion(self) -> None:
        """Test adversarial de evasión: ``from opentelemetry import sdk`` elude la
        comprobación naïve (registra solo "opentelemetry", no prohibido).  Con el
        fix que registra también "opentelemetry.sdk" el alias calificado sí cae
        bajo el prefijo prohibido "opentelemetry.sdk" y es detectado (AD-B7-3)."""
        evasion_source = textwrap.dedent(
            """\
            # Forma de evasión: from opentelemetry import sdk
            # Una comprobación naïve registra solo "opentelemetry" (no prohibido).
            # El fix registra también "opentelemetry.sdk" → detectado.
            from opentelemetry import sdk

            provider = sdk.trace.TracerProvider()
            """
        )
        modules = _extract_imported_modules(evasion_source)
        violations = [
            m for m in modules if any(m == f or m.startswith(f + ".") for f in _FORBIDDEN_PREFIXES)
        ]
        assert violations, (
            "La brecha de evasión debería ser detectada: 'from opentelemetry import sdk' "
            "debe producir 'opentelemetry.sdk' como módulo registrado y ser marcado como "
            f"violación.  Módulos detectados: {modules}"
        )
        assert any(
            v == "opentelemetry.sdk" or v.startswith("opentelemetry.sdk.") for v in violations
        )
