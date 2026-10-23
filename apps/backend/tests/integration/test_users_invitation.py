"""Integration: invitation state, send on signup and resend, against REAL Postgres.

Spec: user-invitations §el-envio-es-best-effort-y-ocurre-despues-del-commit,
§el-reenvio-solo-va-a-un-pending-y-al-email-de-su-fila,
§el-reenvio-se-limita-por-ventana-deslizante,
§los-registros-de-invitacion-nunca-contienen-emails; api-endpoints
§get-users-gestion-de-org-admin, §post-users-invitation-reenvia-la-invitacion-de-un-pending
(change ``usuarios-invitacion-y-borrado``, design D4, D7).

WHY THIS FILE NEEDS A REAL DATABASE
-----------------------------------
- "the mail leaves after the commit" is only observable from ANOTHER connection;
- the claim is one conditional ``UPDATE`` on a locked row, and "two concurrent
  resends send once" is a fact about two sessions, not about one;
- the stale-result guard (``invitation_last_sent_at = :claimed_at``) is a WHERE
  clause whose effect only Postgres decides;
- RLS is what makes another organization's row a 404.

The mailer is ALWAYS ``FakeInvitationMailer`` through ``dependency_overrides``: no
test here talks to SES. Every instant comes from the frozen app clock
(``invitation_throttle._app_clock``), never from the database.

ROLES: seeding and inspection use the container owner (bypasses RLS); every request
runs as ``mobeats_app``. ISOLATION: each test seeds its own organization.

The helpers are a trimmed copy of ``test_users_lifecycle.py``'s: importing fixtures
from another test module would couple the two containers' lifecycles.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_identity_resolver,
    get_invitation_mailer,
)
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services import invitation_throttle
from mobeats_kb.domain.value_objects.access import ADMIN_PERMISSION_KEYS
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from mobeats_kb.ports.invitation_mailer_port import InvitationMailerPort
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BEARER = {"Authorization": "Bearer some.valid.token"}
_FULL_ADMIN = AccessProfile(is_admin=True, admin_permissions=ADMIN_PERMISSION_KEYS)

#: The frozen app clock: 2027-01-15, with a fraction. Far from the real date on
#: purpose, so an instant taken from Postgres ``now()`` instead would be visible.
_FROZEN = 1_800_000_000.25
_NOW = datetime.fromtimestamp(_FROZEN, tz=UTC)


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> Callable[[datetime], None]:
    """Freeze the invitation app clock at ``_NOW``; the returned setter moves it."""
    monkeypatch.setattr(invitation_throttle, "_app_clock", lambda: _FROZEN)

    def _move(to: datetime) -> None:
        monkeypatch.setattr(invitation_throttle, "_app_clock", lambda: to.timestamp())

    return _move


# ---------------------------------------------------------------------------
# Container
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def invitation_pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def owner_url(invitation_pg_container: PostgresEndpoint) -> str:
    return invitation_pg_container.owner_url()


@pytest.fixture(scope="module")
def app_url(invitation_pg_container: PostgresEndpoint) -> str:
    return invitation_pg_container.async_url(_APP_USER, _APP_PASSWORD)


# ---------------------------------------------------------------------------
# Seeding and inspection (owner)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Org:
    org_id: str


async def _owner_exec(owner_url: str, statements: list[tuple[str, dict[str, Any]]]) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for sql, params in statements:
                await conn.execute(sa.text(sql), params)
    finally:
        await engine.dispose()


async def _new_org(owner_url: str) -> _Org:
    org = _Org(org_id=str(uuid.uuid4()))
    await _owner_exec(
        owner_url,
        [("INSERT INTO orgs (id, name) VALUES (:id, 'Org Invitaciones')", {"id": org.org_id})],
    )
    return org


async def _add_user(
    owner_url: str,
    org: _Org,
    *,
    status: str = "active",
    is_admin: bool = False,
    email: str | None = None,
    display_name: str | None = None,
    last_sent_at: datetime | None = None,
    recent_sends: tuple[datetime, ...] = (),
    last_error: str | None = None,
) -> str:
    """Insert one user; only a non-``pending`` row carries an ``idp_subject``."""
    user_id = str(uuid.uuid4())
    await _owner_exec(
        owner_url,
        [
            (
                "INSERT INTO users (id, org_id, email, display_name, status, is_admin, "
                "idp_subject, invitation_last_sent_at, invitation_recent_sends, "
                "invitation_last_error) "
                "VALUES (:id, :o, :e, :d, :s, :adm, :idp, :sent, :recent, :err)",
                {
                    "id": user_id,
                    "o": org.org_id,
                    "e": email or f"u.{user_id[:8]}@tekiio.com",
                    "d": display_name if display_name is not None else f"Usuario {user_id[:8]}",
                    "s": status,
                    "adm": is_admin,
                    "idp": None if status == "pending" else f"idp|{user_id}",
                    "sent": last_sent_at,
                    "recent": list(recent_sends),
                    "err": last_error,
                },
            )
        ],
    )
    return user_id


@dataclass(frozen=True)
class _InvitationRow:
    status: str
    last_sent_at: datetime | None
    recent_sends: tuple[datetime, ...]
    last_error: str | None


async def _read_invitation(owner_url: str, user_id: str) -> _InvitationRow | None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT status, invitation_last_sent_at, invitation_recent_sends, "
                        "invitation_last_error FROM users WHERE id = :id"
                    ),
                    {"id": user_id},
                )
            ).first()
    finally:
        await engine.dispose()
    if row is None:
        return None
    return _InvitationRow(
        status=str(row.status),
        last_sent_at=row.invitation_last_sent_at,
        recent_sends=tuple(row.invitation_recent_sends),
        last_error=row.invitation_last_error,
    )


# ---------------------------------------------------------------------------
# HTTP client: real app, real sessionmaker as mobeats_app, fixed caller, fake mailer
# ---------------------------------------------------------------------------


class _FixedResolver:
    def __init__(self, *, org: _Org, user_id: str, access: AccessProfile) -> None:
        self._org = org
        self._user_id = user_id
        self._access = access

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        del user_id, iat
        return self._identity()

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return self._identity()

    def _identity(self) -> ResolvedIdentity:
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=self._org.org_id,
            status="active",
            email="caller@tekiio.com",
            display_name="Caller",
            access=self._access,
        )


_ClientFactory = Callable[..., TestClient]


@pytest.fixture
def make_client(app_url: str) -> Iterator[_ClientFactory]:
    """A TestClient acting as ``(org, user_id, access)`` with ``mailer`` composed.

    ``workspace_domains`` overrides ``google_workspace_hd`` (the raw comma list);
    ``None`` keeps the process settings. The LAST call wins.
    """
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    def _factory(
        org: _Org,
        user_id: str,
        access: AccessProfile = _FULL_ADMIN,
        *,
        mailer: InvitationMailerPort,
        workspace_domains: str | None = None,
    ) -> TestClient:
        mock_auth = AsyncMock()
        mock_auth.verify_token.return_value = Claims(
            sub=user_id,
            org_id=org.org_id,
            project_ids=(),
            roles={},
            jti="jti-invitation",
            exp=9_999_999_999,
        )
        app.dependency_overrides[get_auth_port] = lambda: mock_auth
        app.dependency_overrides[get_identity_resolver] = lambda: _FixedResolver(
            org=org, user_id=user_id, access=access
        )
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        app.dependency_overrides[get_invitation_mailer] = lambda: mailer
        if workspace_domains is not None:
            settings = get_settings().model_copy(update={"google_workspace_hd": workspace_domains})
            app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app, raise_server_exceptions=False)

    try:
        yield _factory
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


# ---------------------------------------------------------------------------
# GET /users — invitation state, only for pending users
# ---------------------------------------------------------------------------


async def test_get_users_exposes_invitation_state_only_for_pending_users(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: el estado de invitación viaja solo para los pending.

    A ``pending`` with a failed send one hour ago and another 25 h ago, and an
    ``active``. ``sends_last_24h`` counts with the APP clock: under Postgres
    ``now()`` (2026) both sends of 2027 would count and the value would be 2.
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    one_hour_ago = _NOW - timedelta(hours=1)
    pending = await _add_user(
        owner_url,
        org,
        status="pending",
        last_sent_at=one_hour_ago,
        recent_sends=(_NOW - timedelta(hours=25), one_hour_ago),
        last_error="timeout",
    )
    active = await _add_user(owner_url, org)
    client = make_client(org, admin, mailer=FakeInvitationMailer(enabled=True))

    resp = client.get("/users", headers=_BEARER)

    assert resp.status_code == 200, resp.text
    by_id = {item["id"]: item for item in resp.json()["users"]}
    invitation = by_id[pending].get("invitation", "<missing>")
    assert isinstance(invitation, dict), by_id[pending]
    assert datetime.fromisoformat(invitation["last_sent_at"]) == one_hour_ago
    assert invitation == {
        "last_sent_at": invitation["last_sent_at"],
        "sends_last_24h": 1,
        "last_error": "timeout",
    }
    assert "invitation" in by_id[active] and by_id[active]["invitation"] is None, by_id[active]
    assert by_id[admin]["invitation"] is None


# ---------------------------------------------------------------------------
# POST /users — send after the commit, best-effort, never changes the 201
# ---------------------------------------------------------------------------


def _signup_body(email: str) -> dict[str, Any]:
    return {"first_name": "Lucía", "last_name": "Pérez", "email": email, "is_admin": False}


async def _user_id_by_email(owner_url: str, email: str) -> str | None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            value = (
                await conn.execute(sa.text("SELECT id FROM users WHERE email = :e"), {"e": email})
            ).scalar_one_or_none()
    finally:
        await engine.dispose()
    return None if value is None else str(value)


async def test_post_users_with_a_failing_mailer_still_returns_201_with_invitation_failed(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: un mailer que rechaza no convierte el alta en error.

    The failed send is recorded AND counted: the signup claimed the row in its
    ``INSERT`` (D4: failed sends count, the signup is 1 of 5).
    """
    from mobeats_kb.ports.invitation_mailer_port import InvitationErrorCode, SendOutcome
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    mailer = FakeInvitationMailer(outcome=SendOutcome.failed(InvitationErrorCode.TIMEOUT))
    client = make_client(org, admin, mailer=mailer)
    email = f"lucia.{uuid.uuid4().hex[:8]}@tekiio.com"

    resp = client.post("/users", json=_signup_body(email), headers=_BEARER)

    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    assert resp.json().get("invitation") == {"status": "failed"}, resp.json()
    user_id = await _user_id_by_email(owner_url, email)
    assert user_id is not None
    row = await _read_invitation(owner_url, user_id)
    assert row == _InvitationRow(
        status="pending", last_sent_at=_NOW, recent_sends=(_NOW,), last_error="timeout"
    ), row
    assert len(mailer.sent_messages) == 1


async def test_post_users_with_an_accepting_mailer_returns_201_sent_to_the_row_email(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: un envío aceptado se informa como sent.

    The message goes to the email of the CREATED ROW, greets the new user by the
    name the row stores and names the actor by THEIR row: nothing of the text
    comes from anywhere but the database and the settings.
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True, display_name="Martín Admin")
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)
    email = f"lucia.{uuid.uuid4().hex[:8]}@tekiio.com"

    resp = client.post("/users", json=_signup_body(email), headers=_BEARER)

    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    assert resp.json().get("invitation") == {"status": "sent"}, resp.json()
    assert [message.to for message in mailer.sent_messages] == [email]
    text = mailer.sent_messages[0].text
    assert text.startswith("Hola Lucía Pérez, Martín Admin te dio acceso"), text
    assert get_settings().frontend_origin in text
    user_id = await _user_id_by_email(owner_url, email)
    assert user_id is not None
    row = await _read_invitation(owner_url, user_id)
    assert row is not None and row.last_error is None and row.last_sent_at == _NOW, row


async def test_post_users_sends_only_after_the_row_is_committed(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: el mail sale cuando la fila ya está confirmada.

    At the instant ``send`` is called the fake reads the row from ANOTHER
    connection: inside the transaction that connection would see nothing.
    """
    from mobeats_kb.ports.invitation_mailer_port import InvitationMessage
    from tests.support.invitation_doubles import FakeInvitationMailer

    seen_at_send: list[str | None] = []

    async def _look_from_another_connection(message: InvitationMessage) -> None:
        seen_at_send.append(await _user_id_by_email(owner_url, message.to))

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    mailer = FakeInvitationMailer(on_send=_look_from_another_connection)
    client = make_client(org, admin, mailer=mailer)
    email = f"lucia.{uuid.uuid4().hex[:8]}@tekiio.com"

    resp = client.post("/users", json=_signup_body(email), headers=_BEARER)

    assert resp.status_code == 201, resp.text
    assert len(seen_at_send) == 1, "control: the mailer MUST have been called once"
    assert seen_at_send[0] is not None, "the row MUST be committed before the mail leaves"
    assert seen_at_send[0] == await _user_id_by_email(owner_url, email)


async def test_a_stale_send_result_does_not_overwrite_a_later_claim(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: el resultado de un envío viejo no pisa el de un
    reclamo posterior.

    The signup claims at ``T1``. While its send is in flight, a later claim at
    ``T2`` lands (written here from another connection, as a resend would) and
    clears the error. Then the ``T1`` send fails: recording it is guarded by
    ``invitation_last_sent_at = T1``, so it touches nothing.
    """
    from mobeats_kb.ports.invitation_mailer_port import (
        InvitationErrorCode,
        InvitationMessage,
        SendOutcome,
    )
    from tests.support.invitation_doubles import FakeInvitationMailer

    later = _NOW + timedelta(seconds=90)

    async def _a_later_claim_lands(message: InvitationMessage) -> None:
        await _owner_exec(
            owner_url,
            [
                (
                    "UPDATE users SET invitation_last_sent_at = :t2, "
                    "invitation_recent_sends = array_append(invitation_recent_sends, :t2), "
                    "invitation_last_error = NULL WHERE email = :e",
                    {"t2": later, "e": message.to},
                )
            ],
        )

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    mailer = FakeInvitationMailer(
        outcome=SendOutcome.failed(InvitationErrorCode.REJECTED), on_send=_a_later_claim_lands
    )
    client = make_client(org, admin, mailer=mailer)
    email = f"lucia.{uuid.uuid4().hex[:8]}@tekiio.com"

    resp = client.post("/users", json=_signup_body(email), headers=_BEARER)

    assert resp.status_code == 201, resp.text
    assert resp.json().get("invitation") == {"status": "failed"}, resp.json()
    user_id = await _user_id_by_email(owner_url, email)
    assert user_id is not None
    row = await _read_invitation(owner_url, user_id)
    assert row is not None
    assert row.last_sent_at == later, f"control: the later claim MUST be in place: {row}"
    assert row.recent_sends == (_NOW, later), row
    assert row.last_error is None, "a stale send result MUST NOT overwrite a later claim"
