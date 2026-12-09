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
import time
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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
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
    name the row stores: nothing of the text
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
    assert text.startswith("Hola Lucía Pérez:\n\nTe damos la bienvenida"), text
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


# ---------------------------------------------------------------------------
# POST /users/{user_id}/invitation — resend, only to a pending, only to its row
# ---------------------------------------------------------------------------


def _resend(client: TestClient, user_id: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(f"/users/{user_id}/invitation", json=body, headers=_BEARER)


def _unique_email(local: str, domain: str = "tekiio.com") -> str:
    return f"{local}.{uuid.uuid4().hex[:8]}@{domain}"


async def test_resend_invitation_with_the_flag_off_returns_409_and_claims_nothing(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: con el envío apagado, 409 sin tocar la fila."""
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    pending = await _add_user(owner_url, org, status="pending")
    before = await _read_invitation(owner_url, pending)
    mailer = FakeInvitationMailer(enabled=False)
    client = make_client(org, admin, mailer=mailer)

    resp = _resend(client, pending)

    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"
    assert resp.json().get("code") == "invitations_disabled", resp.text
    assert await _read_invitation(owner_url, pending) == before
    assert mailer.sent_messages == []


async def test_resend_invitation_without_permission_or_cross_org_sends_nothing(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: sin permiso o sobre otra organización.

    403 without the permission; with it, another organization's ``pending`` is
    the SAME 404 as an unknown id (RLS, no existence oracle). No send, no claim.
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org)
    pending = await _add_user(owner_url, org, status="pending")
    foreign_org = await _new_org(owner_url)
    foreign_pending = await _add_user(owner_url, foreign_org, status="pending")
    before = {uid: await _read_invitation(owner_url, uid) for uid in (pending, foreign_pending)}
    mailer = FakeInvitationMailer()

    without_key = make_client(org, member, AccessProfile(is_admin=False), mailer=mailer)
    forbidden = _resend(without_key, pending)
    assert forbidden.status_code == 403, f"{forbidden.status_code}: {forbidden.text}"

    client = make_client(org, admin, mailer=mailer)
    foreign = _resend(client, foreign_pending)
    unknown = _resend(client, str(uuid.uuid4()))
    assert foreign.status_code == 404, f"{foreign.status_code}: {foreign.text}"
    assert unknown.status_code == 404, f"{unknown.status_code}: {unknown.text}"
    assert foreign.json() | {"instance": None} == unknown.json() | {"instance": None}
    assert "code" not in foreign.json()

    assert mailer.sent_messages == [], "no case may send"
    for uid, row in before.items():
        assert await _read_invitation(owner_url, uid) == row, "no case may claim"


async def test_resend_invitation_sends_to_the_email_of_the_row(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: el reenvío va al email de la fila.

    200 ``sent``; the ONLY message goes to the stored email, and the claim is in
    the row: ``last_sent_at`` and one send in the list, both at the app clock.
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    email = _unique_email("ana")
    pending = await _add_user(owner_url, org, status="pending", email=email)
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)

    resp = _resend(client, pending)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json() == {"status": "sent", "error": None}, resp.json()
    assert [message.to for message in mailer.sent_messages] == [email]
    row = await _read_invitation(owner_url, pending)
    assert row == _InvitationRow(
        status="pending", last_sent_at=_NOW, recent_sends=(_NOW,), last_error=None
    ), row


async def test_resend_invitation_ignores_any_recipient_in_the_request(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: un cuerpo con otra dirección no cambia el destinatario."""
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    email = _unique_email("ana")
    pending = await _add_user(owner_url, org, status="pending", email=email)
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)

    resp = _resend(client, pending, {"email": "otro@tekiio.com", "to": "otro@tekiio.com"})

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert [message.to for message in mailer.sent_messages] == [email]
    assert all("otro@tekiio.com" not in message.to for message in mailer.sent_messages)


async def test_resend_invitation_to_a_non_pending_user_returns_409_and_sends_nothing(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: un usuario que no está pending no recibe reenvíos.

    Both rows have no send history, so the throttle would let them through: only
    the status check stands between them and a mail.
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    active = await _add_user(owner_url, org, status="active")
    inactive = await _add_user(owner_url, org, status="inactive")
    before = {uid: await _read_invitation(owner_url, uid) for uid in (active, inactive)}
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)

    for target in (active, inactive):
        resp = _resend(client, target)
        assert resp.status_code == 409, f"{target}: {resp.status_code}: {resp.text}"
        assert resp.json().get("code") == "user_not_pending", resp.text
        assert await _read_invitation(owner_url, target) == before[target]
    assert mailer.sent_messages == []


async def test_resend_invitation_outside_the_workspace_domains_returns_422_and_keeps_the_row(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: un pending fuera de dominio no recibe reenvíos.

    The rule checks the ROW's email (decision 4: existing rows are kept, they
    just cannot be invited).
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    legacy = await _add_user(
        owner_url, org, status="pending", email=_unique_email("x", domain="gmail.com")
    )
    before = await _read_invitation(owner_url, legacy)
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer, workspace_domains="tekiio.com")

    resp = _resend(client, legacy)

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert resp.json().get("code") == "email_domain_not_allowed", resp.text
    assert resp.json().get("allowed_domains") == ["tekiio.com"]
    assert "gmail.com" not in resp.text
    assert await _read_invitation(owner_url, legacy) == before, "the row MUST stay intact"
    assert mailer.sent_messages == []


async def test_resend_invitation_failure_exposes_only_the_closed_code(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: un fallo de SES no expone su respuesta cruda."""
    from mobeats_kb.ports.invitation_mailer_port import InvitationErrorCode, SendOutcome
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    email = _unique_email("ana")
    pending = await _add_user(owner_url, org, status="pending", email=email)
    mailer = FakeInvitationMailer(outcome=SendOutcome.failed(InvitationErrorCode.REJECTED))
    client = make_client(org, admin, mailer=mailer)

    resp = _resend(client, pending)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json() == {"status": "failed", "error": "rejected"}, resp.json()
    assert email not in resp.text and email.split("@")[0] not in resp.text
    row = await _read_invitation(owner_url, pending)
    assert row is not None and row.last_error == "rejected", row


# ---------------------------------------------------------------------------
# The throttle in the database: one conditional claim on the locked row (D4)
# ---------------------------------------------------------------------------


async def test_second_resend_within_60_seconds_returns_429_cooldown(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: el segundo reenvío en menos de un minuto es 429."""
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    ten_seconds_ago = _NOW - timedelta(seconds=10)
    pending = await _add_user(
        owner_url,
        org,
        status="pending",
        last_sent_at=ten_seconds_ago,
        recent_sends=(ten_seconds_ago,),
    )
    before = await _read_invitation(owner_url, pending)
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)

    resp = _resend(client, pending)

    assert resp.status_code == 429, f"Expected 429, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body.get("code") == "invitation_cooldown", body
    assert body.get("retry_after_seconds") == 50, body
    assert resp.headers.get("Retry-After") == "50"
    assert mailer.sent_messages == []
    assert await _read_invitation(owner_url, pending) == before, "a refused claim writes nothing"


async def test_sixth_send_within_24_hours_counting_the_signup_and_failures_returns_429(
    owner_url: str,
    make_client: _ClientFactory,
    frozen_clock: Callable[[datetime], None],
) -> None:
    """spec user-invitations §Scenario: el sexto envío en 24 h es 429, contando el alta y
    los fallidos.

    The signup's send fails, then four resends 30 min apart (more than 24 min, so
    a ``24 hours`` -> ``24 minutes`` mutant would forget the oldest), two of them
    failed. The sixth attempt, still inside 24 h of the signup, is refused until
    the signup's send leaves the window.
    """
    from mobeats_kb.ports.invitation_mailer_port import InvitationErrorCode, SendOutcome
    from tests.support.invitation_doubles import FakeInvitationMailer

    failed = SendOutcome.failed(InvitationErrorCode.UNAVAILABLE)
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    mailer = FakeInvitationMailer(outcome=failed)
    client = make_client(org, admin, mailer=mailer)
    email = _unique_email("lucia")

    signup = client.post("/users", json=_signup_body(email), headers=_BEARER)
    assert signup.status_code == 201 and signup.json()["invitation"] == {"status": "failed"}
    user_id = await _user_id_by_email(owner_url, email)
    assert user_id is not None

    instants = [_NOW + timedelta(minutes=30 * step) for step in range(1, 5)]
    outcomes = [failed, SendOutcome.sent("m-2"), failed, SendOutcome.sent("m-4")]
    for instant, outcome in zip(instants, outcomes, strict=True):
        frozen_clock(instant)
        mailer.outcome = outcome
        resp = _resend(client, user_id)
        assert resp.status_code == 200, f"at {instant}: {resp.status_code}: {resp.text}"

    sixth_at = _NOW + timedelta(hours=2, minutes=30)
    frozen_clock(sixth_at)
    sixth = _resend(client, user_id)

    assert sixth.status_code == 429, f"Expected 429, got {sixth.status_code}: {sixth.text}"
    assert sixth.json().get("code") == "invitation_daily_limit", sixth.json()
    expected_wait = int((_NOW + timedelta(hours=24) - sixth_at).total_seconds())
    assert sixth.json().get("retry_after_seconds") == expected_wait, sixth.json()
    assert sixth.headers.get("Retry-After") == str(expected_wait)
    assert len(mailer.sent_messages) == 5, "the refused sixth MUST NOT reach the mailer"
    row = await _read_invitation(owner_url, user_id)
    assert row is not None and row.recent_sends == (_NOW, *instants), row


# ---------------------------------------------------------------------------
# The claim SQL's own boundaries (review RELIABILITY-001/002). The pure
# `retry_after` already pins them; these pin the SQL that actually decides, which
# only has to MIRROR it. A refusal by the SQL that `retry_after` would allow still
# answers 429 (the fail-closed fallback in `claim_resend`), so a 200 is the proof.
# ---------------------------------------------------------------------------


async def test_resend_prunes_sends_older_than_24_hours_and_keeps_only_the_new_claim(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: un envío de hace más de 24 h deja de contar.

    Five sends, ALL older than 24 h: none counts, so the resend is allowed, and the
    stored list keeps only the new claim. Without the prune the list would grow to
    six and trip the ``cardinality <= 5`` CHECK (a 500); a window wider than 24 h
    would count the five and refuse (a 429).
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    old = tuple(_NOW - timedelta(hours=hours) for hours in (30, 29, 28, 27, 25))
    pending = await _add_user(
        owner_url, org, status="pending", last_sent_at=old[-1], recent_sends=old
    )
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)

    resp = _resend(client, pending)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert len(mailer.sent_messages) == 1
    row = await _read_invitation(owner_url, pending)
    assert row is not None and row.recent_sends == (_NOW,), row


@pytest.mark.parametrize(
    "old_age",
    [timedelta(hours=24), timedelta(hours=25)],
    ids=["exactly_24h", "older_than_24h"],
)
async def test_resend_with_four_recent_sends_drops_the_one_outside_the_window(
    owner_url: str, make_client: _ClientFactory, old_age: timedelta
) -> None:
    """spec user-invitations §Scenario: un envío de hace más de 24 h deja de contar.

    Four sends inside the window plus one that is not (at exactly 24 h it already
    does not count: a send counts while ``s > now - 24 h``). Allowed, and the old
    one leaves the stored list. ``>`` -> ``>=`` in either the count or the prune
    dies at ``exactly_24h`` (a 429, or six elements and a 500).
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    recent = tuple(_NOW - timedelta(hours=hours) for hours in (4, 3, 2, 1))
    pending = await _add_user(
        owner_url,
        org,
        status="pending",
        last_sent_at=recent[-1],
        recent_sends=(_NOW - old_age, *recent),
    )
    client = make_client(org, admin, mailer=FakeInvitationMailer())

    resp = _resend(client, pending)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    row = await _read_invitation(owner_url, pending)
    assert row is not None and row.recent_sends == (*recent, _NOW), row


async def test_resend_at_exactly_60_seconds_after_the_last_send_is_allowed(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: el segundo reenvío en menos de un minuto es 429
    (su borde: a los 60 s exactos ya se permite)."""
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    sixty_seconds_ago = _NOW - timedelta(seconds=60)
    pending = await _add_user(
        owner_url,
        org,
        status="pending",
        last_sent_at=sixty_seconds_ago,
        recent_sends=(sixty_seconds_ago,),
    )
    client = make_client(org, admin, mailer=FakeInvitationMailer())

    resp = _resend(client, pending)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    row = await _read_invitation(owner_url, pending)
    assert row is not None and row.recent_sends == (sixty_seconds_ago, _NOW), row


async def test_resend_at_59_seconds_after_the_last_send_returns_429_cooldown(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: el segundo reenvío en menos de un minuto es 429
    (su borde: a los 59 s todavía se rechaza, esperando 1 s)."""
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    fifty_nine_seconds_ago = _NOW - timedelta(seconds=59)
    pending = await _add_user(
        owner_url,
        org,
        status="pending",
        last_sent_at=fifty_nine_seconds_ago,
        recent_sends=(fifty_nine_seconds_ago,),
    )
    before = await _read_invitation(owner_url, pending)
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)

    resp = _resend(client, pending)

    assert resp.status_code == 429, f"Expected 429, got {resp.status_code}: {resp.text}"
    assert resp.json().get("code") == "invitation_cooldown", resp.json()
    assert resp.json().get("retry_after_seconds") == 1, resp.json()
    assert mailer.sent_messages == []
    assert await _read_invitation(owner_url, pending) == before, "a refused claim writes nothing"


async def _wait_until_another_app_backend_waits_on_a_lock(
    owner_url: str, *, not_pid: int, timeout_s: float = 15.0
) -> str | None:
    """``None`` once a ``mobeats_app`` backend other than ``not_pid`` waits on a lock;
    on timeout, a snapshot of the other backends. ``AUTOCOMMIT`` so every poll
    reads ``pg_stat_activity`` as it is now (molde ``test_users_lifecycle.py``)."""
    engine = create_async_engine(
        owner_url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with engine.connect() as conn:
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                waiting = (
                    await conn.execute(
                        sa.text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE usename = :app AND pid <> :pid AND wait_event_type = 'Lock'"
                        ),
                        {"app": _APP_USER, "pid": not_pid},
                    )
                ).scalar_one()
                if int(waiting) > 0:
                    return None
                await asyncio.sleep(0.05)
            others = (
                await conn.execute(
                    sa.text(
                        "SELECT pid, state, wait_event_type, wait_event, left(query, 80) "
                        "FROM pg_stat_activity WHERE usename = :app AND pid <> :pid"
                    ),
                    {"app": _APP_USER, "pid": not_pid},
                )
            ).all()
            return f"other {_APP_USER} backends after {timeout_s}s: {[tuple(r) for r in others]}"
    finally:
        await engine.dispose()


async def test_two_concurrent_resends_claim_exactly_once(
    owner_url: str, app_url: str, make_client: _ClientFactory
) -> None:
    """spec user-invitations §Scenario: dos reenvíos concurrentes envían una sola vez.

    PART 1 — the interleaving, forced: T1 runs the route's own claim
    (``claim_resend``) and stays open holding the row lock; the second resend
    (real route) is sent and the test waits until Postgres reports it waiting on
    that lock; T1 commits. The second re-reads the claimed row and is refused.

    PART 2 — two real requests at once, on a fresh ``pending``: exactly one 200,
    one 429, one message.
    """
    from mobeats_kb.api.user_invitations import claim_resend
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)
    claims = Claims(
        sub=admin, org_id=org.org_id, project_ids=(), roles={}, jti="j", exp=9_999_999_999
    )

    # PART 1
    pending = await _add_user(owner_url, org, status="pending")
    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        conn = await engine.connect()
        try:
            pid = int((await conn.execute(sa.text("SELECT pg_backend_pid()"))).scalar_one())
            await conn.commit()
            trans = await conn.begin()
            await set_tenant_guc(conn, claims)
            await claim_resend(conn, target_id=pending, now=_NOW, allowed_domains=())
            second = asyncio.create_task(asyncio.to_thread(_resend, client, pending))
            never_waited = await _wait_until_another_app_backend_waits_on_a_lock(
                owner_url, not_pid=pid
            )
            if never_waited is not None:
                await trans.rollback()
                late = await asyncio.wait_for(second, timeout=15)
                raise AssertionError(
                    f"the second resend never waited on the row lock; it answered "
                    f"{late.status_code}: {late.text}; {never_waited}"
                )
            await trans.commit()
            resp = await asyncio.wait_for(second, timeout=15)
        finally:
            await conn.close()
    finally:
        await engine.dispose()

    assert resp.status_code == 429, f"part 1: {resp.status_code}: {resp.text}"
    assert resp.json().get("code") == "invitation_cooldown", resp.text
    assert mailer.sent_messages == [], "part 1: the refused resend MUST NOT send"
    row = await _read_invitation(owner_url, pending)
    assert row is not None and row.recent_sends == (_NOW,), f"claimed exactly once: {row}"

    # PART 2
    fresh = await _add_user(owner_url, org, status="pending")
    both = await asyncio.gather(
        asyncio.to_thread(_resend, client, fresh), asyncio.to_thread(_resend, client, fresh)
    )
    assert sorted(r.status_code for r in both) == [200, 429], [r.text for r in both]
    assert len(mailer.sent_messages) == 1
    fresh_row = await _read_invitation(owner_url, fresh)
    assert fresh_row is not None and fresh_row.recent_sends == (_NOW,), fresh_row


# ---------------------------------------------------------------------------
# The audit line: the REAL root logger, never caplog (molde test_users_lifecycle.py)
# ---------------------------------------------------------------------------

_SENT_MARKER = "invitation_sent:"


def _sent_fields(line: str) -> dict[str, str]:
    payload = line.split(_SENT_MARKER, 1)[1]
    return dict(pair.split("=", 1) for pair in payload.split())


class _RealLogging:
    """The app's REAL logging, configured INSIDE the test body by ``start()``.

    ``configure_logging`` binds the ``sys.stdout`` of the moment, and pytest swaps
    the capture stream between fixture setup and the call phase: configured in a
    fixture, every line goes to a stream ``capsys`` no longer reads. ``caplog`` is
    not used: it installs its own handler at level 0, so an ``.info`` -> ``.debug``
    mutant would survive it.
    """

    def __init__(self, capsys: pytest.CaptureFixture[str]) -> None:
        self._capsys = capsys

    def start(self) -> None:
        import logging

        from mobeats_kb.api.logging_config import (
            _reset_log_configured_for_tests,
            configure_logging,
        )

        root = logging.getLogger()
        root.handlers.clear()
        root.setLevel(logging.WARNING)
        _reset_log_configured_for_tests()
        configure_logging("INFO")
        logging.getLogger("mobeats_kb.audit").info("audit-capture-control")
        assert "audit-capture-control" in self._capsys.readouterr().out, "the capture is blind"

    def sent_lines(self) -> list[str]:
        out = self._capsys.readouterr().out
        return [line for line in out.splitlines() if _SENT_MARKER in line]


@pytest.fixture
def real_logging(capsys: pytest.CaptureFixture[str]) -> Iterator[_RealLogging]:
    import logging

    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        yield _RealLogging(capsys)
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


async def test_invitation_sent_audit_line_carries_ids_and_outcome_only(
    owner_url: str,
    make_client: _ClientFactory,
    real_logging: _RealLogging,
    frozen_clock: Callable[[datetime], None],
) -> None:
    """spec user-invitations §Scenario: la línea de auditoría lleva solo ids y el resultado.

    A resend that ends ``sent``: exactly one line, exactly the seven keys. A
    second resend (past the cooldown) that fails triangulates the other values:
    ``outcome=failed``, its code, ``message_id=none``. No line carries an email.
    """
    from mobeats_kb.ports.invitation_mailer_port import InvitationErrorCode, SendOutcome
    from tests.support.invitation_doubles import FAKE_MESSAGE_ID, FakeInvitationMailer

    real_logging.start()
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    pending = await _add_user(owner_url, org, status="pending", email=_unique_email("ana"))
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)
    common = {"org_id": org.org_id, "actor_id": admin, "target_id": pending, "via": "resend"}

    assert _resend(client, pending).status_code == 200
    sent_lines = real_logging.sent_lines()
    assert len(sent_lines) == 1, sent_lines
    assert " INFO mobeats_kb.audit " in sent_lines[0], sent_lines[0]
    assert _sent_fields(sent_lines[0]) == {
        **common,
        "outcome": "sent",
        "error": "none",
        "message_id": FAKE_MESSAGE_ID,
    }

    frozen_clock(_NOW + timedelta(minutes=2))
    mailer.outcome = SendOutcome.failed(InvitationErrorCode.THROTTLED)
    assert _resend(client, pending).status_code == 200
    failed_lines = real_logging.sent_lines()
    assert len(failed_lines) == 1, failed_lines
    assert _sent_fields(failed_lines[0]) == {
        **common,
        "outcome": "failed",
        "error": "throttled",
        "message_id": "none",
    }
    for line in sent_lines + failed_lines:
        assert "@" not in line, f"the audit line MUST carry ids only: {line}"


# ---------------------------------------------------------------------------
# edit-user-display-name: a resend after a rename greets with the new name
# ---------------------------------------------------------------------------


async def test_resend_invitation_after_a_rename_greets_with_the_new_name(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: la invitación posterior a un pending saluda con el
    nombre nuevo.

    The recipient name is read from the ROW at send time: renamed through the
    real route, the next resend greets ``Hola Lucía Gómez:``.
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    pending = await _add_user(
        owner_url, org, status="pending", email=_unique_email("lucia"), display_name="Lucía Pérez"
    )
    mailer = FakeInvitationMailer()
    client = make_client(org, admin, mailer=mailer)

    renamed = client.put(
        f"/users/{pending}/display-name", json={"display_name": "Lucía Gómez"}, headers=_BEARER
    )
    assert renamed.status_code == 200, f"rename: {renamed.status_code}: {renamed.text}"
    resp = _resend(client, pending)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert len(mailer.sent_messages) == 1
    text = mailer.sent_messages[0].text
    assert text.startswith("Hola Lucía Gómez:\n\n"), text
