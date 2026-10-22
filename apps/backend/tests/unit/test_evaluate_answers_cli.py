"""Tests for the operator CLI of the answer evaluation (``evaluate_answers.cli``).

Spec: rag-evaluation §evaluacion-por-herramienta-de-operador,
      §dataset-gold-standard-estructura-valida (invalid dataset),
      §reporte-json-comparable-fuera-del-repo (``--out`` refused inside a Git work tree),
      §thresholds-objetivo-prd-6-1 (exit 2 with the report still written),
      §metricas-juzgadas-por-llm-opcionales (``--no-judge``),
      §aislamiento-offline-no-hot-path.

Every guard runs BEFORE the ports are built: a counting ``ports_factory`` proves no
session was opened and no LLM was built when an argument, the dataset or ``--out`` is
rejected.
"""

from __future__ import annotations

import ast
import json
import subprocess
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from mobeats_kb.infrastructure.ops.evaluate_answers import cli
from tests.support.evaluate_answers import (
    CountingSessionmaker,
    ScriptedUseCase,
    fake_ports,
    scripted_use_case,
)

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parents[1]
_SRC = _BACKEND_DIR / "src" / "mobeats_kb"
_TOOL_MODULE = "mobeats_kb.infrastructure.ops.evaluate_answers"
_REQUEST_PATH_PACKAGES = ("api", "workers", "application", "rag", "ports", "domain")

_DATASET = {
    "format_version": 1,
    "cases": [
        {
            "id": "a",
            "turns": [
                {"question": "q1", "expected_sources": ["synthetic-a.md"]},
                {"question": "q2", "expected_sources": ["synthetic-a.md"]},
            ],
        }
    ],
}


class _ExplodingLLM:
    """A judge/LLM that must never be invoked."""

    async def generate_tool(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        raise AssertionError("an LLM was invoked")


class _ScoringLLM:
    """A judge that answers every structured call with ``score``."""

    def __init__(self, score: float) -> None:
        self.score = score
        self.calls = 0

    async def generate_tool(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        return {"score": self.score}


class _PortsFactory:
    """Counts its calls; builds fake ports whose PRIMARY llm (the judge's) is ``llm``."""

    def __init__(self, llm: Any = None) -> None:
        self.calls = 0
        self.sessionmaker = CountingSessionmaker()
        self.llm = llm if llm is not None else _ExplodingLLM()

    def __call__(self) -> Any:
        self.calls += 1
        ports = fake_ports(self.sessionmaker)
        return type(ports)(**{**ports.__dict__, "llm": self.llm})


def _settings() -> SimpleNamespace:
    return SimpleNamespace(
        llm_provider="bedrock",
        bedrock_model_id="primary-P",
        bedrock_fast_model_id="fast-F",
        llm_model="claude-x",
        ollama_chat_model="qwen-x",
        gcp_model_id="gemini-x",
        embedding_provider="bedrock",
        bedrock_embedding_model="cohere-embed-x",
        embedding_model="bge-m3",
    )


@pytest.fixture(autouse=True)
def _explicit_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "_settings", _settings)


def _write_dataset(tmp_path: Path, payload: Any = None) -> Path:
    path = tmp_path / "datasets" / "golden.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload if payload is not None else _DATASET), encoding="utf-8")
    return path


def _argv(
    tmp_path: Path, *extra: str, dataset: Path | None = None, out: Path | None = None
) -> list[str]:
    return [
        "--org-id", str(uuid.uuid4()),
        "--dataset", str(dataset or _write_dataset(tmp_path)),
        "--collection-id", str(uuid.uuid4()),
        "--out", str(out or tmp_path / "reports" / "report.json"),
        *extra,
    ]  # fmt: skip


def _without(argv: list[str], flag: str) -> list[str]:
    i = argv.index(flag)
    return argv[:i] + argv[i + 2 :]


# ---------------------------------------------------------------------------
# Arguments: all required ones, ranges -- rejected before any port exists
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("missing", ["--org-id", "--dataset", "--collection-id", "--out"])
def test_evaluate_answers_requires_org_dataset_collection_and_out(
    tmp_path: Path, missing: str
) -> None:
    factory = _PortsFactory()

    code = cli.main(_without(_argv(tmp_path), missing), ports_factory=factory)

    assert code == 2
    assert factory.calls == 0, "no session and no LLM before the arguments are valid"


@pytest.mark.parametrize(
    "extra",
    [("--runs", "0"), ("--top-k", "0"), ("--top-k", "101")],
    ids=["runs-0", "top-k-0", "top-k-101"],
)
def test_evaluate_answers_rejects_out_of_range_runs_and_top_k(
    tmp_path: Path, extra: tuple[str, str]
) -> None:
    factory = _PortsFactory()

    code = cli.main(_argv(tmp_path, *extra), ports_factory=factory)

    assert code == 2
    assert factory.calls == 0
    assert not (tmp_path / "reports").exists()


@pytest.mark.parametrize(
    "extra", [("--top-k", "1"), ("--top-k", "100"), ("--runs", "1")], ids=["k1", "k100", "r1"]
)
def test_the_bounds_of_runs_and_top_k_are_accepted(tmp_path: Path, extra: tuple[str, str]) -> None:
    factory = _PortsFactory()

    with scripted_use_case():
        code = cli.main(_argv(tmp_path, *extra, "--no-judge"), ports_factory=factory)

    assert code == 0
    assert factory.calls == 1


@pytest.mark.parametrize("flag", ["--org-id", "--collection-id"])
def test_ids_that_are_not_uuids_are_rejected(tmp_path: Path, flag: str) -> None:
    argv = _argv(tmp_path)
    argv[argv.index(flag) + 1] = "not-a-uuid"
    factory = _PortsFactory()

    assert cli.main(argv, ports_factory=factory) == 2
    assert factory.calls == 0


def test_collection_id_is_repeatable(tmp_path: Path) -> None:
    second = str(uuid.uuid4())
    out = tmp_path / "reports" / "report.json"

    with scripted_use_case():
        code = cli.main(
            _argv(tmp_path, "--collection-id", second, "--no-judge", out=out),
            ports_factory=_PortsFactory(),
        )

    assert code == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert len(report["config"]["collection_ids"]) == 2
    assert report["config"]["collection_ids"][1] == second


# ---------------------------------------------------------------------------
# The dataset: rejected whole, before any call
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        {"format_version": 1, "cases": [{"id": "a", "turns": []}]},
        {"format_version": 1, "cases": [{"id": "a", "turns": [{"expected_sources": []}]}]},
        {
            "format_version": 1,
            "cases": [
                {"id": "a", "turns": [{"question": "q", "expected_sources": []}]},
                {"id": "a", "turns": [{"question": "q", "expected_sources": []}]},
            ],
        },
        {**_DATASET, "format_version": 2},
    ],
    ids=["no-turns", "turn-without-question", "repeated-id", "format-version-2"],
)
def test_invalid_dataset_fails_before_any_llm_call(tmp_path: Path, payload: Any) -> None:
    factory = _PortsFactory()

    code = cli.main(
        _argv(tmp_path, dataset=_write_dataset(tmp_path, payload)), ports_factory=factory
    )

    assert code == 2
    assert factory.calls == 0, "neither the sessionmaker nor the LLM were built"
    assert factory.sessionmaker.opened == 0
    assert not (tmp_path / "reports").exists()


# ---------------------------------------------------------------------------
# --out never inside a Git work tree (the report holds real answers)
# ---------------------------------------------------------------------------


def _git_init(path: Path) -> None:
    # A `.git` directory is exactly what `inside_git_work_tree` looks for. Not `git init`:
    # the CI test image has no git binary (FileNotFoundError in test:backend).
    (path / ".git").mkdir(parents=True)


def test_evaluate_answers_refuses_an_out_path_inside_a_git_work_tree(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _git_init(repo)
    # A NESTED subdirectory: a guard looking only at the immediate directory misses it.
    nested = repo / "docs" / "reports"
    nested.mkdir(parents=True)
    factory = _PortsFactory()
    fake = ScriptedUseCase()

    with scripted_use_case(fake):
        code = cli.main(_argv(tmp_path, out=nested / "report.json"), ports_factory=factory)
        # A path whose directories do not exist yet resolves inside the repo too.
        code_missing_dir = cli.main(
            _argv(tmp_path, out=repo / "not" / "yet" / "report.json"), ports_factory=factory
        )

    assert code == code_missing_dir == 2
    assert factory.calls == 0 and fake.constructed == 0, "nothing ran"
    assert list(nested.iterdir()) == [], "no file was written"
    assert not (repo / "not").exists()


def test_an_out_path_outside_any_work_tree_is_accepted(tmp_path: Path) -> None:
    _git_init(tmp_path / "repo")
    # A SIBLING of the repo, not inside it.
    out = tmp_path / "outside" / "report.json"

    with scripted_use_case():
        code = cli.main(_argv(tmp_path, "--no-judge", out=out), ports_factory=_PortsFactory())

    assert code == 0
    assert out.exists()


# ---------------------------------------------------------------------------
# Whole runs: exit codes, --no-judge, the report still written on error
# ---------------------------------------------------------------------------


def test_a_full_run_with_the_judge_writes_the_report_and_exits_0(tmp_path: Path) -> None:
    judge = _ScoringLLM(0.9)
    out = tmp_path / "reports" / "report.json"
    dataset = _write_dataset(tmp_path)

    with scripted_use_case():
        code = cli.main(
            _argv(tmp_path, dataset=dataset, out=out), ports_factory=_PortsFactory(judge)
        )

    assert code == 0
    assert judge.calls > 0, "control: the judge is ON by default"
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["complete"] is True
    assert report["config"]["runs"] == 2, "default --runs"
    assert report["config"]["top_k"] == 10, "default --top-k, as QueryRequest"
    assert report["models"]["judge"] == "primary-P"
    assert report["metrics"]["faithfulness_judged"]["status"] == "pass"
    assert str(dataset) not in out.read_text(encoding="utf-8")


def test_the_report_config_is_the_scope_the_use_case_streamed_with(tmp_path: Path) -> None:
    out = tmp_path / "reports" / "report.json"
    argv = _argv(tmp_path, "--no-judge", "--top-k", "7", "--collection-id", str(uuid.uuid4()))

    with scripted_use_case() as fake:
        code = cli.main(argv, ports_factory=_PortsFactory())

    assert code == 0
    config = json.loads(out.read_text(encoding="utf-8"))["config"]
    assert config["top_k"] == 7 and len(config["collection_ids"]) == 2, "control"
    assert len(fake.streamed) == 4, "control: 2 turns x 2 runs"
    for call in fake.streamed:
        assert call == {
            "collection_ids": tuple(config["collection_ids"]),
            "org_id": config["org_id"],
            "top_k": config["top_k"],
        }, "the report claims the scope the turns really ran with"


def test_a_failing_mapped_metric_exits_1(tmp_path: Path) -> None:
    with scripted_use_case():
        code = cli.main(_argv(tmp_path), ports_factory=_PortsFactory(_ScoringLLM(0.70)))

    assert code == 1


def test_no_judge_makes_no_judge_calls(tmp_path: Path) -> None:
    out = tmp_path / "reports" / "report.json"

    with scripted_use_case() as fake:
        code = cli.main(_argv(tmp_path, "--no-judge", out=out), ports_factory=_PortsFactory())

    assert code == 0, "the exploding judge was never invoked"
    assert fake.constructed == 4, "control: the dataset ran (2 turns x 2 runs)"
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["config"]["judge"] is False
    assert report["metrics"]["faithfulness_judged"]["status"] == "not_evaluated"


def test_exit_code_is_2_on_runner_error_and_report_is_still_written(tmp_path: Path) -> None:
    out = tmp_path / "reports" / "report.json"
    fake = ScriptedUseCase(fail_on=frozenset({"q2"}))

    with scripted_use_case(fake):
        code = cli.main(_argv(tmp_path, "--no-judge", out=out), ports_factory=_PortsFactory())

    assert code == 2
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["complete"] is False
    turns = report["runs"][0]["cases"][0]["turns"]
    assert turns[0]["error"] is None
    assert turns[1]["error"] == "RuntimeError: boom on q2"


def test_an_error_before_any_result_exits_2_without_a_report(tmp_path: Path) -> None:
    out = tmp_path / "reports" / "report.json"

    def _broken_factory() -> Any:
        raise RuntimeError("settings are incomplete")

    assert cli.main(_argv(tmp_path, out=out), ports_factory=_broken_factory) == 2
    assert not out.exists()


def test_help_exits_0() -> None:
    assert cli.main(["--help"], ports_factory=_PortsFactory()) == 0


def test_help_and_argument_errors_need_no_configured_settings() -> None:
    """The real entry point, in a process WITHOUT the app's environment: ``--help`` and
    an argument error must not need settings (they are read only once a run starts)."""
    import os
    import sys

    env = {k: v for k, v in os.environ.items() if not k.endswith("_DATABASE_URL")}
    env["IDENTITY_DATABASE_URL"] = ""  # what makes ``Settings()`` raise
    command = [sys.executable, "-m", _TOOL_MODULE]

    help_run = subprocess.run(  # noqa: S603
        [*command, "--help"], env=env, capture_output=True, text=True, timeout=120, check=False
    )
    usage_run = subprocess.run(  # noqa: S603
        [*command, "--runs", "1"], env=env, capture_output=True, text=True, timeout=120, check=False
    )

    assert help_run.returncode == 0, help_run.stderr[-2000:]
    assert "--collection-id" in help_run.stdout
    assert usage_run.returncode == 2, usage_run.stderr[-2000:]
    assert "required" in usage_run.stderr


# ---------------------------------------------------------------------------
# Offline only: no request path imports it, no CI job runs it
# ---------------------------------------------------------------------------


def _imports_the_tool(source: str) -> list[str]:
    hits = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module] + [f"{node.module}.{alias.name}" for alias in node.names]
        else:
            continue
        hits += [n for n in names if n == _TOOL_MODULE or n.startswith(_TOOL_MODULE + ".")]
    return hits


def test_evaluate_answers_is_not_imported_by_any_request_path() -> None:
    # Control: the detector sees every import form.
    assert _imports_the_tool(f"import {_TOOL_MODULE}.cli")
    assert _imports_the_tool(f"from {_TOOL_MODULE} import runner")
    assert _imports_the_tool("from mobeats_kb.infrastructure.ops import evaluate_answers")
    assert not _imports_the_tool(
        "from mobeats_kb.infrastructure.ops import reingest_letter_spaced_pdfs"
    )

    scanned = 0
    offenders: dict[str, list[str]] = {}
    for package in _REQUEST_PATH_PACKAGES:
        for path in sorted((_SRC / package).rglob("*.py")):
            scanned += 1
            hits = _imports_the_tool(path.read_text(encoding="utf-8"))
            if hits:
                offenders[str(path.relative_to(_SRC))] = hits
    assert scanned > 100, f"control: the request path was really scanned ({scanned} files)"
    assert offenders == {}


def test_no_ci_job_runs_the_answer_evaluation() -> None:
    files = [
        _REPO_ROOT / ".gitlab-ci.yml",
        _REPO_ROOT / "Taskfile.yml",
        *sorted((_REPO_ROOT / ".gitlab" / "ci").glob("*.yml")),
    ]
    assert len(files) >= 3 and all(f.is_file() for f in files), files
    assert any(f.parent.name == "ci" for f in files), "control: .gitlab/ci/*.yml was scanned"

    hits = {
        str(f.relative_to(_REPO_ROOT)): line.strip()
        for f in files
        for line in f.read_text(encoding="utf-8").splitlines()
        if "evaluate_answers" in line or "evaluate-answers" in line
    }
    assert hits == {}
