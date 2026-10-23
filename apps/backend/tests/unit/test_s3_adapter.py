"""Unit tests for S3StorageAdapter (Fase 5.1 RED — B3.5).

Tests use moto (mocked S3) and/or a fake endpoint to verify:
- put/get/delete operations
- domain exception translation (no ClientError leaks)
- agnosticidad MinIO <-> S3 real (endpoint_url=None)
- no hardcoded credentials in the adapter source
- boto3/aioboto3/botocore NOT imported outside adapters/storage/

Strict TDD: written BEFORE the adapter exists (RED phase).

Additional findings tests (adversarial review Fase 5 / B3.5):
- Finding 1: botocore must be in lint-imports forbidden_modules
- Finding 2: IRSA/IAM — credentials kwarg absent when access_key=None
- Finding 3: empty STORAGE_ENDPOINT_URL coerced to None in Settings
- Finding 4: NoSuchBucket → StorageUnavailableError, NOT StorageKeyNotFoundError
- Finding 5: put/delete permanent 4xx (AccessDenied/NoSuchBucket) NOT StorageUnavailableError
- Finding 6: broad except Exception removed — real exceptions re-raised unmasked
- Finding 7: anti-hardcode gate extended to settings.py
- Finding 8: unit coverage of put/get/delete bodies via fake aioboto3
"""

from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

# ---------------------------------------------------------------------------
# Helpers — src paths
# ---------------------------------------------------------------------------

_SRC_ROOT = Path(__file__).resolve().parents[2] / "src" / "mobeats_kb"
_ADAPTER_MODULE = _SRC_ROOT / "infrastructure" / "adapters" / "storage" / "s3_adapter.py"


# ---------------------------------------------------------------------------
# Scenario: no hardcoded credentials in the adapter
# ---------------------------------------------------------------------------


def test_no_hardcoded_credentials_in_adapter() -> None:
    """The adapter source MUST NOT contain hardcoded credential values as actual constants.

    Only checks non-docstring string literals (assignment targets, function args, etc.)
    for credential-like values. Docstrings are intentionally excluded — they may contain
    example values for documentation purposes.
    """
    if not _ADAPTER_MODULE.exists():
        pytest.skip("s3_adapter.py does not exist yet (RED phase)")

    source = _ADAPTER_MODULE.read_text(encoding="utf-8")
    tree = ast.parse(source)

    # Patterns that would indicate ACTUAL hardcoded credentials (not doc examples)
    # AWS key patterns and known default credentials
    suspicious_patterns = [
        r"AKIA[A-Z0-9]{16}",  # AWS access key ID pattern
        r"minioadmin",  # default MinIO credential
        r"minio123",  # another common MinIO credential
    ]

    # Collect only non-docstring string literals
    # AST docstrings appear as the FIRST expression in module/class/function bodies
    docstring_nodes: set[int] = set()
    for node in ast.walk(tree):
        # Module, class, or function docstrings
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                docstring_nodes.add(id(node.body[0].value))

    non_docstring_literals: list[str] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstring_nodes
        ):
            non_docstring_literals.append(node.value)

    all_strings = " ".join(non_docstring_literals)
    for pattern in suspicious_patterns:
        assert not re.search(pattern, all_strings, re.IGNORECASE), (
            f"Found hardcoded credential matching '{pattern}' in s3_adapter.py "
            "(non-docstring string literal). "
            "All config MUST come from constructor parameters (Settings)."
        )


# ---------------------------------------------------------------------------
# Scenario: boto3/aioboto3/botocore NOT imported outside adapters/storage/
# ---------------------------------------------------------------------------


def test_boto_not_imported_outside_adapter() -> None:
    """boto3, aioboto3, and botocore MUST only be imported inside the AWS-facing
    adapters: infrastructure/adapters/storage/ (S3 via aioboto3),
    infrastructure/adapters/search/ (OpenSearch SigV4 via boto3), and
    infrastructure/adapters/embedding/ (Cohere on Bedrock via boto3
    invoke_model), and infrastructure/adapters/drive/ (WIF credential supplier
    fed by boto3 — D12).
    Domain, application, ports, and non-AWS adapters must NEVER import them
    (hexagonal boundary, import-linter).

    This test is a fast AST-based check that complements import-linter.
    """
    boto_modules = {"boto3", "aioboto3", "botocore"}
    # AWS SDK is allowed ONLY in the adapters that actually talk to AWS:
    # storage (S3 via aioboto3), search (OpenSearch SigV4 needs boto3 credentials
    # for AWSV4SignerAsyncAuth), and embedding (Cohere on Bedrock via boto3
    # invoke_model — B8). Every new entry here is a deliberate decision — boto3
    # must never leak into the core.
    allowed_dirs = (
        _SRC_ROOT / "infrastructure" / "adapters" / "storage",
        _SRC_ROOT / "infrastructure" / "adapters" / "search",
        _SRC_ROOT / "infrastructure" / "adapters" / "embedding",
        # drive (drive-shared-drive-sync, D12): la credencial WIF alimenta
        # `AwsSecurityCredentialsSupplier` con boto3 porque el proveedor AWS
        # NATIVO de google-auth lee variables estaticas o el IMDS de EC2, y un
        # pod con IRSA no tiene ninguna de las dos. Es la misma clase de uso que
        # las tres de arriba --hablar con AWS desde un adapter-- y no una
        # excepcion al principio: boto3 sigue sin poder entrar al nucleo.
        _SRC_ROOT / "infrastructure" / "adapters" / "drive",
        # email (usuarios-invitacion-y-borrado, D7): `SesInvitationMailer` envia
        # la invitacion por `sesv2` con aioboto3 y traduce las excepciones de
        # botocore a un codigo cerrado del puerto. Misma clase de uso: hablar con
        # AWS desde un adapter.
        _SRC_ROOT / "infrastructure" / "adapters" / "email",
    )

    violations: list[str] = []

    for py_file in _SRC_ROOT.rglob("*.py"):
        # Skip __pycache__ and the allowed directories
        if "__pycache__" in py_file.parts:
            continue
        if any(py_file.is_relative_to(d) for d in allowed_dirs):
            continue

        try:
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (OSError, SyntaxError):
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in boto_modules:
                        violations.append(f"{py_file.relative_to(_SRC_ROOT)}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                module = (node.module or "").split(".")[0]
                if module in boto_modules:
                    violations.append(
                        f"{py_file.relative_to(_SRC_ROOT)}: from {node.module} import ..."
                    )

    assert not violations, (
        "boto3/aioboto3/botocore MUST only be imported in the AWS-facing adapters\n"
        "(infrastructure/adapters/{storage,search,embedding,drive}/).\n"
        "Violations found:\n" + "\n".join(violations)
    )


# ---------------------------------------------------------------------------
# Scenario: StorageKeyNotFoundError and StorageUnavailableError exist as domain exceptions
# ---------------------------------------------------------------------------


def test_storage_domain_exceptions_exist() -> None:
    """StorageKeyNotFoundError and StorageUnavailableError MUST exist as domain
    exceptions (in ports/ or domain/exceptions/) — NOT in the adapter.
    The adapter translates boto exceptions; callers catch domain exceptions
    WITHOUT importing boto3.
    """
    # Try to import from ports (preferred hexagonal location)
    try:
        from mobeats_kb.ports.storage_port import (  # noqa: F401
            StorageKeyNotFoundError,
            StorageUnavailableError,
        )

        return  # found in ports — OK
    except ImportError:
        pass

    # Fallback: try domain/exceptions
    try:
        from mobeats_kb.domain.exceptions import (  # noqa: F401
            StorageKeyNotFoundError,
            StorageUnavailableError,
        )

        return  # found in domain exceptions — OK
    except ImportError:
        pass

    pytest.fail(
        "StorageKeyNotFoundError and StorageUnavailableError must be importable from "
        "mobeats_kb.ports.storage_port or mobeats_kb.domain.exceptions. "
        "They must NOT be defined in the adapter (hexagonal boundary)."
    )


def test_storage_exceptions_are_not_in_adapter() -> None:
    """The domain storage exceptions MUST NOT be defined inside the adapter module.

    They should live in ports/ or domain/exceptions/ so callers can catch them
    without importing from infrastructure.
    """
    if not _ADAPTER_MODULE.exists():
        pytest.skip("s3_adapter.py does not exist yet (RED phase)")

    source = _ADAPTER_MODULE.read_text(encoding="utf-8")
    # The adapter may re-raise/use them, but MUST NOT define them
    assert "class StorageKeyNotFoundError" not in source, (
        "StorageKeyNotFoundError MUST NOT be defined in the adapter — "
        "define it in ports/storage_port.py or domain/exceptions/"
    )
    assert "class StorageUnavailableError" not in source, (
        "StorageUnavailableError MUST NOT be defined in the adapter — "
        "define it in ports/storage_port.py or domain/exceptions/"
    )


# ---------------------------------------------------------------------------
# Scenario: adapter implements StoragePort
# ---------------------------------------------------------------------------


def test_adapter_implements_storage_port() -> None:
    """S3StorageAdapter MUST be a concrete implementation of StoragePort ABC."""
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter
    from mobeats_kb.ports.storage_port import StoragePort

    assert issubclass(S3StorageAdapter, StoragePort), (
        "S3StorageAdapter MUST subclass StoragePort ABC"
    )


# ---------------------------------------------------------------------------
# Scenario: agnosticidad MinIO <-> S3 real
# ---------------------------------------------------------------------------


def test_adapter_works_with_minio_endpoint() -> None:
    """Instantiating S3StorageAdapter with an endpoint_url MUST succeed (MinIO mode).

    The adapter stores the kwargs and does NOT perform any I/O at construction time.
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    adapter = S3StorageAdapter(
        endpoint_url="http://localhost:9000",
        access_key="minioadmin",
        secret_key="minioadmin",  # noqa: S106 - test credentials
        region="us-east-1",
        bucket_raw="mobeats-kb-raw",
    )
    # Just instantiation — no I/O. Verify the endpoint is stored.
    assert adapter is not None


def test_adapter_works_without_endpoint_url() -> None:
    """Instantiating S3StorageAdapter with endpoint_url=None MUST succeed (AWS S3 mode).

    endpoint_url=None makes aioboto3 point to real AWS S3 — no if in business logic.
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    adapter = S3StorageAdapter(
        endpoint_url=None,  # real AWS S3
        access_key="some-key",
        secret_key="some-secret",  # noqa: S106 - test credentials
        region="us-east-1",
        bucket_raw="mobeats-kb-raw",
    )
    assert adapter is not None


def test_adapter_no_if_on_endpoint_in_business_logic() -> None:
    """The adapter MUST NOT contain 'if endpoint_url' branching in business logic.

    The agnosticidad is achieved by passing endpoint_url (or None) directly to
    aioboto3, which handles the None case natively. No branching needed.
    """
    if not _ADAPTER_MODULE.exists():
        pytest.skip("s3_adapter.py does not exist yet (RED phase)")

    source = _ADAPTER_MODULE.read_text(encoding="utf-8")
    # Detect naive "if endpoint_url:" / "if self._endpoint_url:" branches
    # Allow legitimate patterns like "if ... is not None" in __init__ only for
    # building the kwargs dict (that is NOT business logic branching).
    # We look for any conditional in the three method bodies that checks endpoint.
    tree = ast.parse(source)

    # Find all method definitions in S3StorageAdapter
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and "S3StorageAdapter" in node.name:
            for item in ast.walk(node):
                if isinstance(item, ast.FunctionDef) and item.name in (
                    "put_object",
                    "get_object",
                    "delete_object",
                ):
                    # Check for if-conditions that mention endpoint
                    for subnode in ast.walk(item):
                        if isinstance(subnode, ast.If):
                            # Serialize the condition to check for endpoint references
                            cond_src = ast.unparse(subnode.test)
                            if "endpoint" in cond_src.lower():
                                violations.append(
                                    f"Method {item.name} has 'if endpoint' branch: {cond_src}"
                                )

    assert not violations, (
        "Business methods MUST NOT branch on endpoint_url — "
        "pass it directly to aioboto3 (None = AWS S3, str = MinIO).\n" + "\n".join(violations)
    )


# =============================================================================
# NEW TESTS — Adversarial review findings (Fase 5 / B3.5)
# =============================================================================

_SETTINGS_MODULE = _SRC_ROOT / "api" / "settings.py"
# _SRC_ROOT = apps/backend/src/mobeats_kb — go up 2 levels to apps/backend
_PYPROJECT = _SRC_ROOT.parents[1] / "pyproject.toml"  # apps/backend/pyproject.toml


# ---------------------------------------------------------------------------
# Finding 1: botocore MUST be in lint-imports forbidden_modules
# ---------------------------------------------------------------------------


def test_botocore_in_lint_imports_forbidden_modules() -> None:
    """botocore MUST be forbidden for the pure layers (domain/application/ports) in pyproject.

    Without this, `from botocore.exceptions import X` in ports/domain/application
    passes lint-imports green — the hexagonal gate is broken.

    Verified STRUCTURALLY (tomllib) against the invariant — "a forbidden contract whose
    source_modules include the domain layer also forbids botocore" — NOT against the
    contract's NAME. The contract may be renamed when new pure layers are added (e.g. B5
    added `rag`, turning "Domain is pure" into "Domain/application/ports/rag are pure")
    without weakening this guard. A name-coupled assertion would break spuriously on such
    renames; this one only breaks if botocore actually stops being forbidden.
    """
    assert _PYPROJECT.exists(), f"pyproject.toml not found at {_PYPROJECT}"
    config = tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))
    contracts = config["tool"]["importlinter"]["contracts"]

    domain_forbids_botocore = any(
        contract.get("type") == "forbidden"
        and "mobeats_kb.domain" in contract.get("source_modules", [])
        and "botocore" in contract.get("forbidden_modules", [])
        for contract in contracts
    )
    assert domain_forbids_botocore, (
        "botocore MUST appear in forbidden_modules of a 'forbidden' contract whose "
        "source_modules include mobeats_kb.domain. Without it, "
        "`from botocore.exceptions import X` in ports/domain/application passes "
        "lint-imports green and the hexagonal boundary is broken."
    )


# ---------------------------------------------------------------------------
# Finding 2: IRSA/IAM — credentials kwarg absent when access_key=None
# ---------------------------------------------------------------------------


def test_adapter_no_credentials_kwarg_when_access_key_is_none() -> None:
    """When access_key=None, _client_kwargs MUST NOT contain aws_access_key_id.

    This allows boto's default credential chain (IRSA/instance-profile) to resolve
    instead of being overridden with None/empty string which breaks signing.
    """
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    adapter = S3StorageAdapter(
        endpoint_url=None,
        access_key=None,  # type: ignore[arg-type]  # intentional IRSA scenario
        secret_key=None,  # type: ignore[arg-type]
        region="us-east-1",
        bucket_raw="mobeats-kb-raw",
    )
    assert "aws_access_key_id" not in adapter._client_kwargs, (
        "When access_key=None, aws_access_key_id MUST be absent from _client_kwargs "
        "so boto's default credential chain (IRSA) resolves."
    )
    assert "aws_secret_access_key" not in adapter._client_kwargs, (
        "When secret_key=None, aws_secret_access_key MUST be absent from _client_kwargs."
    )


def test_adapter_includes_credentials_kwarg_when_access_key_provided() -> None:
    """When access_key is provided, _client_kwargs MUST contain aws_access_key_id."""
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    adapter = S3StorageAdapter(
        endpoint_url="http://localhost:9000",
        access_key="mykey",
        secret_key="mysecret",  # noqa: S106 - test credentials
        region="us-east-1",
        bucket_raw="mobeats-kb-raw",
    )
    assert adapter._client_kwargs.get("aws_access_key_id") == "mykey"
    assert adapter._client_kwargs.get("aws_secret_access_key") == "mysecret"


# ---------------------------------------------------------------------------
# Finding 3: Settings — empty string STORAGE_ENDPOINT_URL coerced to None
# ---------------------------------------------------------------------------


def test_settings_empty_endpoint_url_coerced_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """STORAGE_ENDPOINT_URL='' MUST coerce to None in Settings (not empty string).

    An empty string passed to boto3.client('s3', endpoint_url='') raises
    ValueError: Invalid endpoint. None → AWS S3 real. '' → crash.
    """
    from mobeats_kb.api.settings import Settings

    monkeypatch.setenv("STORAGE_ENDPOINT_URL", "")
    s = Settings()
    assert s.storage_endpoint_url is None, (
        "STORAGE_ENDPOINT_URL='' MUST be coerced to None by a field_validator. "
        "Passing endpoint_url='' to boto3 raises ValueError: Invalid endpoint."
    )


def test_settings_none_default_for_endpoint_url() -> None:
    """storage_endpoint_url default MUST be None (not a hardcoded MinIO URL).

    MinIO local sets STORAGE_ENDPOINT_URL via ConfigMap explicitly (same pattern as
    DATABASE_URL/REDIS_URL). The code default must be None so prod without override
    reaches AWS S3 correctly.
    """
    from mobeats_kb.api.settings import Settings

    # Read the field default directly from the model without env influence
    field_info = Settings.model_fields["storage_endpoint_url"]
    assert field_info.default is None, (
        "storage_endpoint_url default MUST be None so that prod without STORAGE_ENDPOINT_URL "
        "set correctly targets AWS S3. MinIO local sets the URL explicitly via ConfigMap."
    )


def test_settings_no_minioadmin_defaults() -> None:
    """storage_access_key and storage_secret_key defaults MUST be None (not 'minioadmin').

    Hardcoded 'minioadmin' as default means a prod-without-overrides deployment silently
    signs with minioadmin against real S3 instead of using IRSA/instance-profile.
    """
    from mobeats_kb.api.settings import Settings

    ak_field = Settings.model_fields["storage_access_key"]
    sk_field = Settings.model_fields["storage_secret_key"]
    assert ak_field.default is None, (
        "storage_access_key default MUST be None (not 'minioadmin'). "
        "MinIO local injects keys via Secret/env. Hardcoded default breaks IAM/IRSA."
    )
    assert sk_field.default is None, "storage_secret_key default MUST be None (not 'minioadmin')."


# ---------------------------------------------------------------------------
# Finding 7: anti-hardcode gate must cover settings.py too
# ---------------------------------------------------------------------------


def test_no_hardcoded_credentials_in_settings() -> None:
    """settings.py MUST NOT contain hardcoded credential values like 'minioadmin'.

    The existing gate only scans s3_adapter.py; this test closes the gap.
    """
    assert _SETTINGS_MODULE.exists(), f"settings.py not found at {_SETTINGS_MODULE}"

    source = _SETTINGS_MODULE.read_text(encoding="utf-8")
    tree = ast.parse(source)

    suspicious_patterns = [
        r"AKIA[A-Z0-9]{16}",
        r"minioadmin",
        r"minio123",
    ]

    # Collect non-docstring string literals (same approach as existing adapter gate)
    docstring_nodes: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                docstring_nodes.add(id(node.body[0].value))

    non_docstring_literals: list[str] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstring_nodes
        ):
            non_docstring_literals.append(node.value)

    all_strings = " ".join(non_docstring_literals)
    for pattern in suspicious_patterns:
        assert not re.search(pattern, all_strings, re.IGNORECASE), (
            f"Found hardcoded credential matching '{pattern}' in settings.py. "
            "Defaults for storage_access_key/storage_secret_key MUST be None — "
            "MinIO local injects keys via Secret/env."
        )


# ---------------------------------------------------------------------------
# Finding 4 & 5: error translation — fake aioboto3 session (no Docker needed)
# ---------------------------------------------------------------------------


def _make_client_error(code: str, message: str = "test error") -> botocore.exceptions.ClientError:  # type: ignore[name-defined]  # noqa: F821
    """Build a botocore ClientError with a given error Code."""
    from botocore.exceptions import ClientError

    return ClientError(
        error_response={"Error": {"Code": code, "Message": message}},
        operation_name="TestOp",
    )


def _make_adapter_with_fake_client(fake_client_cm: MagicMock) -> S3StorageAdapter:  # type: ignore[name-defined]  # noqa: F821
    """Return an S3StorageAdapter whose aioboto3 session is patched to return fake_client_cm."""
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    adapter = S3StorageAdapter(
        endpoint_url="http://localhost:9000",
        access_key="k",
        secret_key="s",  # noqa: S106
        region="us-east-1",
        bucket_raw="test-bucket",
    )
    adapter._session = MagicMock()
    adapter._session.client.return_value = fake_client_cm
    return adapter


def _fake_client_cm(s3_mock: AsyncMock) -> MagicMock:
    """Build an async context manager that yields s3_mock."""
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=s3_mock)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


# Finding 4: NoSuchBucket on get_object → StoragePermanentError/StorageUnavailableError
#             (never StorageKeyNotFoundError)
@pytest.mark.asyncio
async def test_get_object_nosuchbucket_raises_unavailable() -> None:
    """get_object with NoSuchBucket MUST NOT raise StorageKeyNotFoundError.

    A missing/misconfigured bucket is an infra/config error, not 'key not found'.
    The Fase 10 worker uses StorageKeyNotFoundError to mean 'document deleted' — masking
    a config error as 'not found' would cause silent data loss.

    Acceptable: StoragePermanentError (preferred — permanent config error, don't retry)
                or StorageUnavailableError (transient signal).
    Not acceptable: StorageKeyNotFoundError (completely wrong semantics).
    """
    from mobeats_kb.ports.storage_port import StorageError, StorageKeyNotFoundError

    s3_mock = AsyncMock()
    s3_mock.get_object.side_effect = _make_client_error("NoSuchBucket")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    exc: Exception | None = None
    try:
        await adapter.get_object(bucket="missing-bucket", key="any/key")
    except StorageKeyNotFoundError as e:
        pytest.fail(
            f"NoSuchBucket MUST NOT raise StorageKeyNotFoundError — got {type(e).__name__}. "
            "This masks bucket misconfiguration as 'document not found'."
        )
    except StorageError as e:
        exc = e  # StoragePermanentError or StorageUnavailableError — both acceptable

    assert exc is not None, "Expected a StorageError subclass to be raised for NoSuchBucket"


# Finding 5: put_object permanent 4xx (NoSuchBucket, AccessDenied) NOT StorageUnavailableError
@pytest.mark.asyncio
async def test_put_object_nosuchbucket_raises_storage_error_not_unavailable() -> None:
    """put_object with NoSuchBucket MUST NOT raise StorageUnavailableError.

    StorageUnavailableError semantically means 'transient, retry'. AccessDenied/NoSuchBucket
    are permanent config failures — the worker must NOT retry them forever.
    They MUST raise StorageError (base) or a dedicated StoragePermanentError.
    """
    from mobeats_kb.ports.storage_port import StorageError, StorageUnavailableError

    s3_mock = AsyncMock()
    s3_mock.put_object.side_effect = _make_client_error("NoSuchBucket")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    exc: Exception | None = None
    try:
        await adapter.put_object(bucket="bad-bucket", key="k", data=b"data")
    except StorageError as e:
        exc = e
    except Exception as e:
        pytest.fail(f"Expected a StorageError subclass, got {type(e).__name__}: {e}")

    assert exc is not None, "Expected a StorageError to be raised for NoSuchBucket on put"
    assert not isinstance(exc, StorageUnavailableError), (
        "NoSuchBucket on put_object MUST NOT raise StorageUnavailableError "
        "(transient signal). It is a permanent config error."
    )


@pytest.mark.asyncio
async def test_put_object_access_denied_raises_storage_error_not_unavailable() -> None:
    """put_object with AccessDenied MUST NOT raise StorageUnavailableError."""
    from mobeats_kb.ports.storage_port import StorageError, StorageUnavailableError

    s3_mock = AsyncMock()
    s3_mock.put_object.side_effect = _make_client_error("AccessDenied")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    exc: Exception | None = None
    try:
        await adapter.put_object(bucket="b", key="k", data=b"d")
    except StorageError as e:
        exc = e

    assert exc is not None
    assert not isinstance(exc, StorageUnavailableError), (
        "AccessDenied on put_object MUST NOT be reported as StorageUnavailableError."
    )


@pytest.mark.asyncio
async def test_delete_object_nosuchbucket_raises_storage_error_not_unavailable() -> None:
    """delete_object with NoSuchBucket MUST NOT raise StorageUnavailableError."""
    from mobeats_kb.ports.storage_port import StorageError, StorageUnavailableError

    s3_mock = AsyncMock()
    s3_mock.delete_object.side_effect = _make_client_error("NoSuchBucket")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    exc: Exception | None = None
    try:
        await adapter.delete_object(bucket="bad-bucket", key="k")
    except StorageError as e:
        exc = e

    assert exc is not None
    assert not isinstance(exc, StorageUnavailableError), (
        "NoSuchBucket on delete_object MUST NOT raise StorageUnavailableError."
    )


# Finding 6: broad except Exception must NOT swallow programming bugs
@pytest.mark.asyncio
async def test_put_object_programming_bug_not_masked_as_unavailable() -> None:
    """A KeyError/TypeError in the adapter body MUST NOT become StorageUnavailableError.

    The broad `except Exception` + string heuristic swallows adapter bugs and makes
    the worker retry a defect forever. Real exceptions must propagate.
    """

    s3_mock = AsyncMock()
    # Simulate a programming bug: put_object returns a dict missing expected key
    # We inject a KeyError (as would happen if response parsing had a bug)
    s3_mock.put_object.side_effect = KeyError("unexpected_key")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    with pytest.raises(KeyError):
        await adapter.put_object(bucket="b", key="k", data=b"d")


@pytest.mark.asyncio
async def test_get_object_programming_bug_not_masked_as_unavailable() -> None:
    """A TypeError in get_object body MUST NOT become StorageUnavailableError."""

    s3_mock = AsyncMock()
    s3_mock.get_object.side_effect = TypeError("bad type")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    with pytest.raises(TypeError):
        await adapter.get_object(bucket="b", key="k")


# Finding 8: unit coverage of happy-path put/get/delete bodies
@pytest.mark.asyncio
async def test_put_object_happy_path_unit() -> None:
    """put_object MUST call s3.put_object with correct parameters (unit, no Docker)."""
    s3_mock = AsyncMock()
    s3_mock.put_object.return_value = {}
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    await adapter.put_object(bucket="b", key="k/file.txt", data=b"hello", content_type="text/plain")

    s3_mock.put_object.assert_called_once_with(
        Bucket="b",
        Key="k/file.txt",
        Body=b"hello",
        ContentType="text/plain",
    )


@pytest.mark.asyncio
async def test_get_object_happy_path_unit() -> None:
    """get_object MUST call s3.get_object and read the Body stream (unit, no Docker)."""
    body_mock = AsyncMock()
    body_mock.read.return_value = b"file contents"
    s3_mock = AsyncMock()
    s3_mock.get_object.return_value = {"Body": body_mock}
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    result = await adapter.get_object(bucket="b", key="k/file.txt")

    assert result == b"file contents"
    s3_mock.get_object.assert_called_once_with(Bucket="b", Key="k/file.txt")


@pytest.mark.asyncio
async def test_delete_object_happy_path_unit() -> None:
    """delete_object MUST call s3.delete_object with correct parameters (unit, no Docker)."""
    s3_mock = AsyncMock()
    s3_mock.delete_object.return_value = {}
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    await adapter.delete_object(bucket="b", key="k/file.txt")

    s3_mock.delete_object.assert_called_once_with(Bucket="b", Key="k/file.txt")


@pytest.mark.asyncio
async def test_get_object_nosuchkey_raises_key_not_found_unit() -> None:
    """get_object with NoSuchKey MUST raise StorageKeyNotFoundError (unit, no Docker)."""
    from mobeats_kb.ports.storage_port import StorageKeyNotFoundError

    s3_mock = AsyncMock()
    s3_mock.get_object.side_effect = _make_client_error("NoSuchKey")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    with pytest.raises(StorageKeyNotFoundError):
        await adapter.get_object(bucket="b", key="missing.txt")


@pytest.mark.asyncio
async def test_endpoint_connection_error_raises_unavailable_unit() -> None:
    """EndpointConnectionError MUST raise StorageUnavailableError (unit, no Docker)."""
    from botocore.exceptions import EndpointConnectionError

    from mobeats_kb.ports.storage_port import StorageUnavailableError

    s3_mock = AsyncMock()
    s3_mock.put_object.side_effect = EndpointConnectionError(endpoint_url="http://dead:9999")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    with pytest.raises(StorageUnavailableError):
        await adapter.put_object(bucket="b", key="k", data=b"d")


# ---------------------------------------------------------------------------
# Branch coverage: non-permanent ClientError + EndpointConnectionError
# for put_object, get_object, and delete_object (lines 135, 170, 174, 195, 205)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_put_object_non_permanent_client_error_raises_unavailable() -> None:
    """put_object: non-permanent ClientError (e.g. InternalError) → StorageUnavailableError.

    Permanent errors (AccessDenied, NoSuchBucket) are tested separately; this test
    covers the else-branch (line 135): any ClientError with a code NOT in
    _PERMANENT_ERROR_CODES raises StorageUnavailableError, not StoragePermanentError.
    """
    from mobeats_kb.ports.storage_port import StorageUnavailableError

    s3_mock = AsyncMock()
    s3_mock.put_object.side_effect = _make_client_error("InternalError", "transient server error")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    with pytest.raises(StorageUnavailableError, match="put_object"):
        await adapter.put_object(bucket="b", key="k", data=b"d", content_type="text/plain")


@pytest.mark.asyncio
async def test_get_object_non_permanent_client_error_raises_unavailable() -> None:
    """get_object: non-permanent ClientError (e.g. ServiceUnavailable) → StorageUnavailableError.

    Covers the else-branch at line 170: a ClientError whose code is not in
    _NOT_FOUND_ERROR_CODES and not in _PERMANENT_ERROR_CODES is treated as
    a transient error and re-raised as StorageUnavailableError.
    """
    from mobeats_kb.ports.storage_port import StorageUnavailableError

    s3_mock = AsyncMock()
    s3_mock.get_object.side_effect = _make_client_error("ServiceUnavailable", "try again later")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    with pytest.raises(StorageUnavailableError, match="get_object"):
        await adapter.get_object(bucket="b", key="k")


@pytest.mark.asyncio
async def test_get_object_endpoint_connection_error_raises_unavailable() -> None:
    """get_object: EndpointConnectionError → StorageUnavailableError (line 174).

    Complements the existing put_object EndpointConnectionError test.
    """
    from botocore.exceptions import EndpointConnectionError

    from mobeats_kb.ports.storage_port import StorageUnavailableError

    s3_mock = AsyncMock()
    s3_mock.get_object.side_effect = EndpointConnectionError(endpoint_url="http://dead:9999")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    with pytest.raises(StorageUnavailableError, match="get_object"):
        await adapter.get_object(bucket="b", key="missing.txt")


@pytest.mark.asyncio
async def test_delete_object_endpoint_connection_error_raises_unavailable() -> None:
    """delete_object: EndpointConnectionError → StorageUnavailableError (line 195).

    Complements the get_object / put_object EndpointConnectionError tests.
    """
    from botocore.exceptions import EndpointConnectionError

    from mobeats_kb.ports.storage_port import StorageUnavailableError

    s3_mock = AsyncMock()
    s3_mock.delete_object.side_effect = EndpointConnectionError(endpoint_url="http://dead:9999")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    with pytest.raises(StorageUnavailableError, match="delete_object"):
        await adapter.delete_object(bucket="b", key="k")


@pytest.mark.asyncio
async def test_delete_object_non_permanent_client_error_raises_unavailable() -> None:
    """delete_object: non-permanent ClientError → StorageUnavailableError (line 205).

    Permanent errors (NoSuchBucket, AccessDenied) are tested separately. This
    test covers the else-branch: any ClientError with a code NOT in
    _PERMANENT_ERROR_CODES raises StorageUnavailableError.
    """
    from mobeats_kb.ports.storage_port import StorageUnavailableError

    s3_mock = AsyncMock()
    s3_mock.delete_object.side_effect = _make_client_error("RequestTimeout", "timeout")
    adapter = _make_adapter_with_fake_client(_fake_client_cm(s3_mock))

    with pytest.raises(StorageUnavailableError, match="delete_object"):
        await adapter.delete_object(bucket="b", key="k")
