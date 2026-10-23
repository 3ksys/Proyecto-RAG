"""SesInvitationMailer — ``InvitationMailerPort`` over Amazon SES v2 (design D7).

Change: usuarios-invitacion-y-borrado.

Spec: ``user-invitations`` §el-adapter-de-ses-tiene-techo-de-tiempo-y-errores-cerrados
and §los-registros-de-invitacion-nunca-contienen-emails.

Hexagonal rule: aioboto3/botocore are imported ONLY here (import-linter contract).

TIME
----
The send runs inside the request, after the commit, so it is bounded twice:
botocore's ``connect_timeout=2`` / ``read_timeout=4`` with at most 2 attempts, AND
``asyncio.timeout`` as a hard ceiling over the whole call (client creation included).
Two attempts of 2 + 4 s could exceed 8 s; the ceiling is what actually bounds the
request.

ERRORS
------
``send`` NEVER raises (port contract): every failure becomes one code of the closed
set, and the catch-all at the end is load-bearing — without it an unknown exception
would turn a 201 for an already-committed user into a 500.

LOGS
----
SES error messages embed the recipient address. The WARNING therefore carries only
the closed code, the AWS error code and the exception CLASS name — never
``str(exc)``, never ``exc_info``. Success logs the ``MessageId`` only.

IAM/IRSA: no credentials are passed, so boto's default chain (the pod's IRSA role)
signs the call — same model as ``S3StorageAdapter``.
"""

from __future__ import annotations

import asyncio
import logging
from email.utils import formataddr
from typing import Any

import aioboto3
from botocore.config import Config
from botocore.exceptions import (
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    ReadTimeoutError,
)

from mobeats_kb.ports.invitation_mailer_port import (
    InvitationErrorCode,
    InvitationMailerPort,
    InvitationMessage,
    SendOutcome,
)

SES_TOTAL_TIMEOUT_SECONDS = 8.0

_CLIENT_CONFIG = Config(
    connect_timeout=2,
    read_timeout=4,
    retries={"max_attempts": 2, "mode": "standard"},
)

_REJECTED_AWS_CODES = frozenset(
    {
        "MessageRejected",
        "MailFromDomainNotVerifiedException",
        "AccountSuspendedException",
        "SendingPausedException",
        "NotFoundException",
    }
)
_THROTTLED_AWS_CODES = frozenset({"TooManyRequestsException", "LimitExceededException"})

_CHARSET = "UTF-8"

_logger = logging.getLogger("mobeats_kb.invitations")


def _code_of_client_error(exc: ClientError) -> tuple[InvitationErrorCode, str]:
    aws_code = str(exc.response.get("Error", {}).get("Code", "") or "none")
    if aws_code in _REJECTED_AWS_CODES:
        return InvitationErrorCode.REJECTED, aws_code
    if aws_code in _THROTTLED_AWS_CODES:
        return InvitationErrorCode.THROTTLED, aws_code
    return InvitationErrorCode.UNEXPECTED, aws_code


class SesInvitationMailer(InvitationMailerPort):
    """Sends one invitation through ``sesv2`` ``SendEmail``; enabled by construction."""

    def __init__(
        self,
        *,
        region: str,
        sender: str,
        sender_name: str,
        configuration_set: str,
        total_timeout_seconds: float = SES_TOTAL_TIMEOUT_SECONDS,
    ) -> None:
        self._session = aioboto3.Session()
        self._region = region
        self._from = formataddr((sender_name, sender), charset="utf-8")
        self._configuration_set = configuration_set
        self._total_timeout_seconds = total_timeout_seconds

    @property
    def enabled(self) -> bool:
        return True

    def _send_email_kwargs(self, message: InvitationMessage) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "FromEmailAddress": self._from,
            "Destination": {"ToAddresses": [message.to]},
            "Content": {
                "Simple": {
                    "Subject": {"Data": message.subject, "Charset": _CHARSET},
                    "Body": {
                        "Text": {"Data": message.text, "Charset": _CHARSET},
                        "Html": {"Data": message.html, "Charset": _CHARSET},
                    },
                }
            },
        }
        if self._configuration_set:
            kwargs["ConfigurationSetName"] = self._configuration_set
        return kwargs

    async def send(self, message: InvitationMessage) -> SendOutcome:
        aws_code = "none"
        try:
            async with asyncio.timeout(self._total_timeout_seconds):
                async with self._session.client(
                    "sesv2", region_name=self._region, config=_CLIENT_CONFIG
                ) as ses:
                    response = await ses.send_email(**self._send_email_kwargs(message))
        except (TimeoutError, ConnectTimeoutError, ReadTimeoutError) as exc:
            return self._failed(InvitationErrorCode.TIMEOUT, aws_code, exc)
        except EndpointConnectionError as exc:
            return self._failed(InvitationErrorCode.UNAVAILABLE, aws_code, exc)
        except ClientError as exc:
            code, aws_code = _code_of_client_error(exc)
            return self._failed(code, aws_code, exc)
        except Exception as exc:  # noqa: BLE001 — the port never raises (see module docstring)
            return self._failed(InvitationErrorCode.UNEXPECTED, aws_code, exc)

        message_id = response.get("MessageId")
        _logger.info("invitation_sent_via_ses: message_id=%s", message_id or "none")
        return SendOutcome.sent(message_id)

    @staticmethod
    def _failed(code: InvitationErrorCode, aws_code: str, exc: BaseException) -> SendOutcome:
        # Class name only: str(exc) of an SES error contains the recipient address.
        _logger.warning(
            "invitation_send_failed: error=%s aws_code=%s exception=%s",
            code.value,
            aws_code,
            type(exc).__name__,
        )
        return SendOutcome.failed(code)
