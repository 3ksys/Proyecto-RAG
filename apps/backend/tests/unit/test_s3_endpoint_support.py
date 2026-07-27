"""Unit tests for the S3/MinIO test-endpoint helpers.

Third service migrated to dual-mode after Postgres and Valkey — see
tests/support/postgres_endpoint.py for the why.

ISOLATION HERE IS ALREADY SESSION-WIDE
--------------------------------------
Unlike Postgres (throwaway database per fixture), the MinIO fixture is
``scope="session"``: every module already shares one bucket today, in container
mode too. So external mode does not need to invent per-module isolation — it only
has to match that behaviour. What it DOES need is a guard, for the same reason as
Valkey: a variable mispointed at a real MinIO/S3 must not scribble test objects
into somebody's real bucket.

THE BUCKET NAME IS DELIBERATELY NOT CONFIGURABLE
------------------------------------------------
Three test modules hardcode ``_BUCKET = "mobeats-kb-raw"`` instead of reading
``bucket_raw`` off the fixture. Exposing a bucket-name env var would therefore be
a footgun: setting it would move the fixture's bucket while the tests kept writing
to the old name, and they would fail for a reason nobody could see. The name stays
pinned to one shared constant until those modules read it from the fixture.
"""

from __future__ import annotations

from tests.support.s3_endpoint import (
    TEST_BUCKET,
    bucket_refusal,
    external_s3_config,
)

# =============================================================================
# external_s3_config — activation + defaults
# =============================================================================


def test_external_mode_is_off_without_endpoint() -> None:
    """No endpoint → None → keep using testcontainers (local default)."""
    assert external_s3_config({}) is None


def test_external_mode_is_off_when_endpoint_is_blank() -> None:
    """A blank endpoint must not half-activate external mode."""
    assert external_s3_config({"KB_TEST_S3_ENDPOINT_URL": "   "}) is None


def test_external_mode_activates_with_minio_defaults() -> None:
    """Endpoint alone is enough; credentials default to the MinIO test values."""
    config = external_s3_config({"KB_TEST_S3_ENDPOINT_URL": "http://localhost:9000"})
    assert config is not None
    assert config.endpoint_url == "http://localhost:9000"
    assert config.access_key == "minioadmin"
    assert config.secret_key == "minioadmin"
    assert config.allow_non_empty is False


def test_external_mode_reads_credentials_and_override() -> None:
    config = external_s3_config(
        {
            "KB_TEST_S3_ENDPOINT_URL": " http://minio:9000 ",
            "KB_TEST_S3_ACCESS_KEY": "key",
            "KB_TEST_S3_SECRET_KEY": "secret",
            "KB_TEST_S3_ALLOW_NON_EMPTY_BUCKET": "yes",
        }
    )
    assert config is not None
    assert config.endpoint_url == "http://minio:9000"
    assert (config.access_key, config.secret_key) == ("key", "secret")
    assert config.allow_non_empty is True


def test_secret_key_is_not_stripped() -> None:
    """Trailing whitespace can be part of a real secret; only the endpoint is trimmed."""
    config = external_s3_config(
        {"KB_TEST_S3_ENDPOINT_URL": "http://h:9000", "KB_TEST_S3_SECRET_KEY": "s3cret "}
    )
    assert config is not None
    assert config.secret_key == "s3cret "


# =============================================================================
# bucket_refusal — the fail-closed guard
# =============================================================================


def test_absent_bucket_is_safe_to_create() -> None:
    """A fresh CI service has no bucket → we create it → nothing to protect."""
    assert bucket_refusal(exists=False, object_count=0, allow_non_empty=False) is None


def test_existing_empty_bucket_is_safe_to_use() -> None:
    """An empty bucket holds no data worth guarding."""
    assert bucket_refusal(exists=True, object_count=0, allow_non_empty=False) is None


def test_existing_non_empty_bucket_is_refused_by_default() -> None:
    """This is the guard: never write test objects into somebody's real bucket."""
    refusal = bucket_refusal(exists=True, object_count=7, allow_non_empty=False)
    assert refusal is not None
    assert "7" in refusal
    assert TEST_BUCKET in refusal
    assert "KB_TEST_S3_ALLOW_NON_EMPTY_BUCKET" in refusal


def test_existing_non_empty_bucket_is_allowed_with_the_override() -> None:
    """The operator can opt in — e.g. leftovers from a crashed run."""
    assert bucket_refusal(exists=True, object_count=7, allow_non_empty=True) is None


def test_override_does_not_invert_the_check() -> None:
    assert bucket_refusal(exists=False, object_count=0, allow_non_empty=True) is None


def test_bucket_name_is_a_single_shared_constant() -> None:
    """Pinned on purpose — three modules hardcode it (see the module docstring)."""
    assert TEST_BUCKET == "mobeats-kb-raw"
