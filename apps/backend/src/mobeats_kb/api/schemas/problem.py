"""RFC 7807 Problem Detail schema (B3.1).

Used as the SINGLE error format for ALL HTTP error responses in the API.
Design §1.2 (G5): ``application/problem+json`` is the format unique
de error end-to-end.

Fields:
  type     — URI identifying the problem type (or "about:blank" for generic)
  title    — Human-readable summary of the problem type (STABLE — not instance-specific)
  status   — HTTP status code (mirrors the status line)
  detail   — Human-readable explanation of THIS occurrence (can be specific for input
              validation errors; MUST be generic for auth/RBAC to avoid oracle leaks)
  instance — URI/path of the request that triggered the error (from request.url.path)
"""

from __future__ import annotations

from pydantic import BaseModel


class ProblemDetail(BaseModel):
    """RFC 7807 Problem Detail.

    Serialized as ``application/problem+json``.
    """

    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    # EXTENSION MEMBER, which RFC 7807 §3.2 allows explicitly — not a parallel error
    # format. Carries a machine-readable cause where one is safe to disclose (design
    # D11): today only identity-resolution rejections set it, and those are only
    # reachable after a token WE signed for that user has already validated. `detail`
    # stays the human string; this is what the client switches a message on, so nobody
    # has to parse prose.
    code: str | None = None
