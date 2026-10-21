"""The RAGAS stub and its dependency are gone.

Spec: rag-evaluation §sin-dependencia-ragas-ni-script-heredado.

``ragas`` could never run where the data is (the image installs ``--no-dev`` and copies
only ``src/``), and it dragged ``langchain-openai``/``openai``/``instructor`` along. The
answer evaluation is ``mobeats_kb.infrastructure.ops.evaluate_answers``.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[2]


def _requirement_names(requirements: list[str]) -> set[str]:
    """``"ragas>=0.2"`` -> ``"ragas"`` (PEP 508 name, normalized)."""
    names = set()
    for requirement in requirements:
        match = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", requirement.strip())
        assert match, requirement
        names.add(re.sub(r"[-_.]+", "-", match.group(0)).lower())
    return names


def test_ragas_is_not_a_backend_dependency() -> None:
    pyproject = tomllib.loads((_BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    groups: dict[str, list[str]] = {"project": pyproject["project"].get("dependencies", [])}
    groups |= {
        f"optional:{k}": v for k, v in pyproject["project"].get("optional-dependencies", {}).items()
    }
    groups |= {f"group:{k}": v for k, v in pyproject.get("dependency-groups", {}).items()}
    groups |= {
        "tool.uv.dev-dependencies": pyproject.get("tool", {})
        .get("uv", {})
        .get("dev-dependencies", [])
    }
    # Control: the parser really sees the dependencies (pytest is a dev dependency).
    assert any("pytest" in _requirement_names(reqs) for reqs in groups.values()), groups.keys()
    offenders = {g: "ragas" for g, reqs in groups.items() if "ragas" in _requirement_names(reqs)}
    assert offenders == {}

    lock = tomllib.loads((_BACKEND_DIR / "uv.lock").read_text(encoding="utf-8"))
    packages = {p["name"] for p in lock["package"]}
    assert "pytest" in packages, "control: the lock was parsed"
    assert "ragas" not in packages


def test_legacy_ragas_eval_directory_is_gone() -> None:
    assert (_BACKEND_DIR / "src").is_dir(), "control: this is the backend directory"
    assert not (_BACKEND_DIR / "eval").exists()
