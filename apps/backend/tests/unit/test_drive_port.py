"""Unit tests for the Drive port contract (spec ``drive-connector``).

Covers the two requirements that constrain the port itself rather than the HTTP
adapter:

- ``credencial-de-drive-por-wif-sin-claves-almacenadas`` — the credential
  configuration MUST NOT accept private-key material, the scope MUST be
  read-only, and a credential failure MUST be distinguishable **by type** from
  "the file is not there".
- ``driveport-expone-listado-descarga-export-y-cambios`` — no use case may
  depend on the Google client; the dependency is only on the port.

Strict TDD: written BEFORE ``ports/drive_port.py`` and
``infrastructure/adapters/drive/`` existed (RED -> GREEN).
"""

from __future__ import annotations

import abc
import ast
import dataclasses
import inspect
from pathlib import Path

import pytest

from mobeats_kb.infrastructure.adapters.drive.http_drive_adapter import HttpDriveAdapter
from mobeats_kb.infrastructure.adapters.drive.wif_credentials import (
    DRIVE_READONLY_SCOPE,
    DriveWifConfig,
)
from mobeats_kb.ports.drive_port import (
    DriveAccessDenied,
    DriveCredentialError,
    DriveError,
    DriveExportTooLarge,
    DriveLinkNotParseable,
    DriveNotFound,
    DrivePort,
)

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_REPO_ROOT = _BACKEND_DIR.parents[1]  # repository root
_SRC = _BACKEND_DIR / "src" / "mobeats_kb"

# Substrings that betray service-account private-key material. `private_key` and
# `private_key_id` are the literal field names of a Google service-account JSON
# key; the rest are the shapes somebody reaches for when smuggling one in.
_PRIVATE_KEY_MARKERS = (
    "private_key",
    "privatekey",
    "service_account_json",
    "sa_json",
    "credentials_json",
    "key_file",
    "keyfile",
    "client_secret",
    "-----begin private key-----",
)


class _ExplodingCredentials:
    """Credential provider that fails the way an un-impersonatable SA fails.

    ``RuntimeError`` on purpose: it is what ``boto3`` / ``google.auth`` surface
    when there is no IRSA identity to exchange. The adapter is the layer that
    MUST translate it into a typed domain error.
    """

    def __init__(self) -> None:
        self.calls = 0

    async def access_token(self) -> str:
        self.calls += 1
        raise RuntimeError("boto3 resolved no AWS credentials - is IRSA wired?")


def test_drive_credentials_never_accept_a_service_account_private_key() -> None:
    """Config carries pool/provider/SA-email/scopes and nothing secret.

    Three independent checks, because each one alone is bypassable:

    1. No declared field name looks like key material.
    2. The dataclass REJECTS an unknown ``private_key`` keyword — a config that
       silently swallowed extra kwargs would pass check 1 and still accept a key.
    3. The default scope set is exactly the read-only Drive scope.

    Plus the other half of the spec scenario: the Secrets the chart mounts for
    the worker carry no Drive key material either.
    """
    field_names = {f.name.lower() for f in dataclasses.fields(DriveWifConfig)}
    offenders = {n for n in field_names if any(m in n for m in _PRIVATE_KEY_MARKERS)}
    assert offenders == set()
    # Non-vacuity: the config really does declare the four non-sensitive fields.
    assert {"pool_id", "provider_id", "service_account_email"} <= field_names

    with pytest.raises(TypeError):
        DriveWifConfig(  # type: ignore[call-arg]
            project_number="645833847673",
            pool_id="mobeats-kb",
            provider_id="mobeats-aws",
            service_account_email="kb-drive-reader@example.iam.gserviceaccount.com",
            private_key="-----BEGIN PRIVATE KEY-----",
        )

    config = DriveWifConfig(
        project_number="645833847673",
        pool_id="mobeats-kb",
        provider_id="mobeats-aws",
        service_account_email="kb-drive-reader@example.iam.gserviceaccount.com",
    )
    assert config.scopes == (DRIVE_READONLY_SCOPE,)
    assert DRIVE_READONLY_SCOPE == "https://www.googleapis.com/auth/drive.readonly"

    chart = _REPO_ROOT / "charts" / "mobeats-kb" / "templates"
    mounted = (chart / "worker-deployment.yaml").read_text(encoding="utf-8").lower()
    mounted += (chart / "secrets.yaml").read_text(encoding="utf-8").lower()
    # `configmaps.yaml` SE SUMO CON LA TAREA 5.9, y no es cosmetico: ese es el
    # archivo donde el cableado positivo puso la identidad de WIF. Sin esta
    # linea, la guarda negativa dejaba de mirar exactamente el archivo que el
    # cableado empezo a tocar -- un `DRIVE_PRIVATE_KEY` ahi habria pasado verde.
    mounted += (chart / "configmaps.yaml").read_text(encoding="utf-8").lower()
    for marker in _PRIVATE_KEY_MARKERS:
        assert f"drive_{marker}" not in mounted
        assert f"drive-{marker.replace('_', '-')}" not in mounted


async def test_drive_credential_failure_is_not_reported_as_missing_content() -> None:
    """A credential that cannot be obtained raises ``DriveCredentialError``.

    Not ``DriveNotFound``, not an empty page, not ``None``. Every read operation
    of the port is exercised because the translation has to live in ONE place;
    a per-method ``try`` would leave whichever method somebody adds next
    reporting a broken credential as "the file is gone".
    """
    credentials = _ExplodingCredentials()
    adapter = HttpDriveAdapter(credentials=credentials)

    operations = (
        ("resolve_link", adapter.resolve_link("https://drive.google.com/drive/folders/abc123XYZ_")),
        ("get_start_page_token", adapter.get_start_page_token("0AFdrive")),
        ("list_changes", adapter.list_changes("0AFdrive", "tok-1")),
        ("get_file", adapter.get_file("file-1")),
        ("get_parents", adapter.get_parents("file-1")),
        ("list_folder_children", adapter.list_folder_children("0AFdrive", "folder-1")),
        ("download", adapter.download("file-1")),
        ("export", adapter.export("file-1", "application/pdf")),
    )
    for name, coro in operations:
        with pytest.raises(DriveCredentialError) as caught:
            await coro
        assert not isinstance(caught.value, DriveNotFound), name
        assert not isinstance(caught.value, DriveAccessDenied), name

    assert credentials.calls == len(operations)


def test_drive_error_taxonomy_distinguishes_every_negative_verdict() -> None:
    """Each cause is its OWN type, so no caller can confuse them by accident.

    The spec asks for three distinguishable causes on the accessibility check
    (unparseable / 404 / 403) and for a credential failure that is not "missing
    content". Four leaf types under one base is the shape that makes
    ``except DriveNotFound`` incapable of swallowing a 403.
    """
    leaves = (
        DriveNotFound,
        DriveAccessDenied,
        DriveLinkNotParseable,
        DriveCredentialError,
        DriveExportTooLarge,
    )
    for leaf in leaves:
        assert issubclass(leaf, DriveError)
    # No leaf is a subclass of another leaf: catching one never catches another.
    for leaf in leaves:
        for other in leaves:
            if leaf is not other:
                assert not issubclass(leaf, other), f"{leaf.__name__} <: {other.__name__}"


def test_drive_port_is_an_abc_with_the_operations_the_spec_requires() -> None:
    """Metadata, binary download, export, start token, change listing, listing.

    Requirement ``driveport-expone-listado-descarga-export-y-cambios`` names
    them as a MINIMUM set; ``resolve_link`` and ``get_parents`` are the two the
    design adds for UC-A2 and for ancestor resolution.
    """
    assert issubclass(DrivePort, abc.ABC)
    required = {
        "resolve_link",
        "get_start_page_token",
        "list_changes",
        "list_folder_children",
        "get_file",
        "get_parents",
        "download",
        "export",
    }
    assert required <= DrivePort.__abstractmethods__
    for name in required:
        assert inspect.iscoroutinefunction(getattr(DrivePort, name)), name


def test_drive_use_cases_depend_only_on_the_drive_port() -> None:
    """No module outside ``infrastructure`` imports the Google/HTTP/AWS clients.

    ``pyproject.toml`` already forbids ``google``/``httpx``/``boto3`` in
    ``domain``/``application``/``ports``/``rag`` via import-linter (verified:
    lines 259/271/297), so this test does NOT duplicate the contract — it pins
    the same boundary from pytest so a broken layering fails the focused test
    run, not only the separate ``lint-imports`` gate.

    It also asserts the port module itself is vendor-free, which is the part
    that has no other guard: ``drive_port.py`` is new, and its whole reason to
    exist is that the Drive SDK stops at the adapter.
    """
    forbidden_roots = {"google", "googleapiclient", "httpx", "boto3", "botocore", "aioboto3"}
    pure_layers = ("ports", "application", "domain", "rag")

    scanned = 0
    for layer in pure_layers:
        for path in (_SRC / layer).rglob("*.py"):
            scanned += 1
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    roots = {alias.name.split(".")[0] for alias in node.names}
                elif isinstance(node, ast.ImportFrom):
                    roots = {(node.module or "").split(".")[0]} if node.level == 0 else set()
                else:
                    continue
                leaked = roots & forbidden_roots
                assert leaked == set(), f"{path.relative_to(_SRC)} imports {sorted(leaked)}"
    # Non-vacuity: the sweep really walked the tree, and the port is in it.
    assert scanned > 20
    assert (_SRC / "ports" / "drive_port.py").exists()
