"""The api image carries the commit it was built from, in ``GIT_SHA``.

``evaluate_answers`` writes ``git_sha`` in its report from the ``GIT_SHA`` environment variable
(``report.git_sha_from_env``). Nothing set it in the pod, so two runs could not be tied to a
commit. The contract now spans two files, and these tests pin both halves:

- ``apps/backend/Dockerfile``: the ``runtime`` stage declares ``ARG GIT_SHA`` and exports it as
  ``ENV GIT_SHA`` (plus the OCI revision label) AFTER its last ``RUN``/``COPY``/``ADD``, so a new
  SHA on every commit invalidates only metadata, never the heavy layers' cache.
- ``.gitlab/ci/build.yml``: the shared ``.buildkit_ecr`` build passes
  ``build-arg:GIT_SHA="$CI_COMMIT_SHA"``, and ``build:api`` inherits that script.

Spec: ``openspec/specs/rag-evaluation/spec.md``, ``reporte-json-comparable-fuera-del-repo``.
"""

from __future__ import annotations

from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[4]
_DOCKERFILE = _REPO_ROOT / "apps" / "backend" / "Dockerfile"
_BUILD_YML = _REPO_ROOT / ".gitlab" / "ci" / "build.yml"
_HEAVY = ("RUN", "COPY", "ADD")


def _instructions(text: str) -> list[str]:
    """Dockerfile instructions with ``\\`` continuations joined and comments dropped."""
    instructions: list[str] = []
    pending = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not pending and (not line or line.startswith("#")):
            continue
        if line.endswith("\\"):
            pending += line[:-1] + " "
            continue
        instructions.append(pending + line)
        pending = ""
    return instructions


def _stages() -> dict[str, list[str]]:
    stages: dict[str, list[str]] = {}
    current: list[str] | None = None
    for instruction in _instructions(_DOCKERFILE.read_text(encoding="utf-8")):
        if instruction.upper().startswith("FROM "):
            name = instruction.split()[-1]
            current = stages.setdefault(name, [])
            continue
        if current is not None:
            current.append(instruction)
    return stages


def _index(stage: list[str], expected: str) -> int:
    matches = [i for i, instruction in enumerate(stage) if instruction == expected]
    assert len(matches) == 1, f"exactly one `{expected}` in the runtime stage; got {len(matches)}"
    return matches[0]


def test_runtime_stage_bakes_git_sha_after_its_last_heavy_layer() -> None:
    stages = _stages()
    assert set(stages) == {"builder", "runtime"}, f"control: both stages parsed ({set(stages)})"
    runtime = stages["runtime"]

    heavy = [i for i, instruction in enumerate(runtime) if instruction.split()[0] in _HEAVY]
    assert len(heavy) >= 5, f"control: the runtime stage's RUN/COPY were found ({len(heavy)})"

    baked = [
        _index(runtime, 'ARG GIT_SHA=""'),
        _index(runtime, "ENV GIT_SHA=${GIT_SHA}"),
        _index(runtime, "LABEL org.opencontainers.image.revision=${GIT_SHA}"),
    ]
    assert baked == sorted(baked), "ARG before the ENV and LABEL that read it"
    assert min(baked) > max(heavy), "GIT_SHA must come after the last RUN/COPY/ADD (cache)"

    assert not [i for i in stages["builder"] if "GIT_SHA" in i], "GIT_SHA belongs to runtime"


def test_ci_api_build_passes_the_commit_sha_as_git_sha() -> None:
    jobs = yaml.safe_load(_BUILD_YML.read_text(encoding="utf-8"))

    shared = "\n".join(jobs[".buildkit_ecr"]["script"])
    assert "buildctl-daemonless.sh build" in shared, "control: the shared build script was read"
    assert '--opt build-arg:GIT_SHA="$CI_COMMIT_SHA"' in shared

    api = jobs["build:api"]
    assert api["extends"] == ".buildkit_ecr"
    assert "script" not in api, "build:api must inherit the shared script, not override it"
