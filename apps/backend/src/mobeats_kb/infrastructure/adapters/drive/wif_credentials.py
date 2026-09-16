"""Workload Identity Federation credentials for Drive, with NO stored key (D12).

Ported from ``scripts/drive_read_probe.py``, which was executed end to end
against dev on 2026-09-16: IRSA identity of the pod -> Google STS -> impersonation
of Tekiio's service account -> Drive API, with three files listed and zero keys.

WHY NOT ``GOOGLE_APPLICATION_CREDENTIALS=cred-config.json``
----------------------------------------------------------
google-auth's native AWS provider reads either static ``AWS_ACCESS_KEY_ID``
variables or the EC2 IMDS. A pod with IRSA has NEITHER — it has
``AWS_WEB_IDENTITY_TOKEN_FILE`` + ``AWS_ROLE_ARN``, which google-auth does not
exchange on its own. ``boto3`` does (``AssumeRoleWithWebIdentity``), so it is
plugged into google-auth through an ``AwsSecurityCredentialsSupplier``
(google-auth >= 2.29; the image ships 2.53.0, verified).

WHAT THIS MODULE REFUSES TO HOLD
--------------------------------
``DriveWifConfig`` is the WHOLE configuration surface and every field of it is
non-sensitive: project number, pool id, provider id, the email of the service
account to impersonate and the scopes. It is ``frozen`` and ``slots``-based, so
an unexpected ``private_key=`` keyword is a ``TypeError`` at construction rather
than an attribute that quietly exists — spec ``drive-connector``:
"MUST NOT almacenar, montar ni leer una clave privada de service account".

The scope is READ-ONLY and is not configurable to anything else by default: a
writable scope would let a defect in the sync mutate the customer's Drive.
"""

from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass, field
from typing import Any

import boto3
from google.auth import aws
from google.auth import exceptions as gauth_exceptions
from google.auth.transport.requests import Request

from mobeats_kb.ports.drive_port import DriveCredentialError

DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"

# Fixed Google hosts. They are part of the protocol, never derived from user
# input — the other half of the anti-SSRF guard that lives in the HTTP adapter.
_STS_TOKEN_URL = "https://sts.googleapis.com/v1/token"  # noqa: S105 - public protocol URL
_IAM_CREDENTIALS_HOST = "https://iamcredentials.googleapis.com"

# Refresh a little before the real expiry so an in-flight request never races it.
_EXPIRY_SKEW_SECONDS = 60

# google-auth ships ``py.typed`` but leaves ``aws.Credentials.__init__`` and
# ``refresh()`` unannotated, so strict mypy reports every call as untyped. The
# escape hatch is declared ONCE here, as an ``Any``-typed factory alias, instead
# of scattering ``# type: ignore`` comments through the module: this repo has
# already measured ``ruff format`` moving such a comment off its error line and
# silently disabling 27 checks (2026-09-01). An alias cannot drift that way.
_AwsCredentialsFactory: Any = aws.Credentials


@dataclass(frozen=True, slots=True)
class DriveWifConfig:
    """Non-sensitive configuration of the Drive credential.

    Every field here is safe in a ConfigMap. There is deliberately no field for
    key material, and ``slots=True`` + ``frozen=True`` means one cannot be added
    at runtime either.
    """

    project_number: str
    pool_id: str
    provider_id: str
    service_account_email: str
    scopes: tuple[str, ...] = field(default=(DRIVE_READONLY_SCOPE,))

    @property
    def audience(self) -> str:
        """The STS audience: identifies the pool provider this pod federates to."""
        return (
            f"//iam.googleapis.com/projects/{self.project_number}/locations/global/"
            f"workloadIdentityPools/{self.pool_id}/providers/{self.provider_id}"
        )

    @property
    def impersonation_url(self) -> str:
        """The iamcredentials endpoint that mints the SA's access token."""
        return (
            f"{_IAM_CREDENTIALS_HOST}/v1/projects/-/serviceAccounts/"
            f"{self.service_account_email}:generateAccessToken"
        )


class Boto3SecurityCredentialsSupplier(aws.AwsSecurityCredentialsSupplier):
    """Hands google-auth the AWS credentials boto3 resolved, IRSA included."""

    def get_aws_security_credentials(
        self, context: Any, request: Any
    ) -> aws.AwsSecurityCredentials:
        credentials = boto3.Session().get_credentials()
        if credentials is None:
            raise DriveCredentialError("boto3 resolved no AWS credentials - is IRSA wired?")
        frozen = credentials.get_frozen_credentials()
        return aws.AwsSecurityCredentials(frozen.access_key, frozen.secret_key, frozen.token)

    def get_aws_region(self, context: Any, request: Any) -> str:
        return os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-east-1"


class WifDriveCredentials:
    """Caches one impersonated access token and refreshes it through google-auth.

    ``access_token()`` is the entire contract the HTTP adapter depends on, which
    is what keeps ``google.auth`` out of every other module.

    The refresh is blocking (google-auth is sync), so it runs in a worker thread
    — an event loop stalled on an STS round trip would block the whole worker.
    """

    def __init__(self, config: DriveWifConfig) -> None:
        self._config = config
        self._credentials: Any = None
        self._lock = asyncio.Lock()

    def _build(self) -> Any:
        return _AwsCredentialsFactory(
            audience=self._config.audience,
            # S106 is a false positive: this is a public protocol URN, not a secret.
            subject_token_type="urn:ietf:params:aws:token-type:aws4_request",  # noqa: S106
            token_url=_STS_TOKEN_URL,
            service_account_impersonation_url=self._config.impersonation_url,
            aws_security_credentials_supplier=Boto3SecurityCredentialsSupplier(),
            scopes=list(self._config.scopes),
        )

    def _refresh_blocking(self) -> str:
        credentials = self._credentials or self._build()
        try:
            credentials.refresh(Request())
        except gauth_exceptions.GoogleAuthError as exc:
            # Every google-auth failure is a CREDENTIAL failure, never "the file
            # is missing" — spec drive-connector is explicit about that.
            message = f"could not impersonate the Drive service account: {exc}"
            raise DriveCredentialError(message) from exc
        self._credentials = credentials
        token = credentials.token
        if not token:
            raise DriveCredentialError("google-auth refreshed without producing a token")
        return str(token)

    def _is_fresh(self) -> bool:
        credentials = self._credentials
        if credentials is None or not credentials.token or credentials.expiry is None:
            return False
        return bool(credentials.expiry.timestamp() - _EXPIRY_SKEW_SECONDS > time.time())

    async def access_token(self) -> str:
        """Return a valid impersonated access token, refreshing when needed."""
        async with self._lock:
            if self._is_fresh() and self._credentials is not None:
                return str(self._credentials.token)
            return await asyncio.to_thread(self._refresh_blocking)
