"""Contract of ``scripts/seed_source.py`` against the collections API.

The script used to POST to ``/projects/{id}/sources`` (a route that no longer
exists) and to read a ``project_ids`` claim the token no longer carries, so
``task demo:ingest`` and ``task backend:seed:source`` were broken. These tests
pin the replacement contract:

- the upload goes to ``POST /collections/{collection_id}/sources/upload`` as
  multipart (``name``, ``content_type``, ``file``);
- with no ``--collection-id`` the script lists ``GET /collections`` and picks
  the first one by name (deterministic, printed);
- the accepted extensions come from the server's
  ``GET /collections/{id}/sources/formats``, never from a hardcoded list.

``scripts/`` is not a package, so the module is loaded by path, the same way
``test_spec_citation_checker_index.py`` loads its checker.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import httpx
import pytest
from pytest_httpx import HTTPXMock

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_SCRIPT = _BACKEND_DIR / "scripts" / "seed_source.py"

API = "http://api.test"
ISSUER = "http://kc.test/realms/mobeats"
TOKEN_URL = f"{ISSUER}/protocol/openid-connect/token"
COLL_A = "11111111-1111-1111-1111-111111111111"
COLL_B = "22222222-2222-2222-2222-222222222222"

FORMATS = {
    "formats": [
        {
            "content_type": "text/markdown",
            "label": "Markdown",
            "extensions": [".md"],
            "max_bytes": 1000,
        },
        {
            "content_type": "text/plain",
            "label": "Texto",
            "extensions": [".txt"],
            "max_bytes": 1000,
        },
    ],
    "max_bytes": 1000,
}


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("seed_source_under_test", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def seed() -> ModuleType:
    return _load()


@pytest.fixture
def doc(tmp_path: Path) -> Path:
    path = tmp_path / "guia.md"
    path.write_text("# Guia\n\nContenido de prueba.\n", encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_BASE_URL", API)
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)


def _mock_token(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="POST", url=TOKEN_URL, json={"access_token": "tok"})


def _mock_formats(httpx_mock: HTTPXMock, collection_id: str) -> None:
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/collections/{collection_id}/sources/formats",
        json=FORMATS,
    )


def _mock_upload(httpx_mock: HTTPXMock, collection_id: str) -> None:
    httpx_mock.add_response(
        method="POST",
        url=f"{API}/collections/{collection_id}/sources/upload",
        status_code=201,
        json={"source_id": "s-1", "job_id": "j-1", "status": "queued"},
    )


def _upload_requests(httpx_mock: HTTPXMock) -> list[httpx.Request]:
    return [r for r in httpx_mock.get_requests() if r.url.path.endswith("/sources/upload")]


def test_uploads_to_the_given_collection_id(
    seed: ModuleType, doc: Path, httpx_mock: HTTPXMock
) -> None:
    _mock_token(httpx_mock)
    _mock_formats(httpx_mock, COLL_B)
    _mock_upload(httpx_mock, COLL_B)

    seed.main(["--collection-id", COLL_B, str(doc)])

    uploads = _upload_requests(httpx_mock)
    assert len(uploads) == 1
    assert str(uploads[0].url) == f"{API}/collections/{COLL_B}/sources/upload"
    assert uploads[0].headers["Authorization"] == "Bearer tok"
    # No request ever touches the retired /projects/... route.
    assert not any("/projects/" in r.url.path for r in httpx_mock.get_requests())


def test_without_collection_id_picks_the_first_collection_by_name(
    seed: ModuleType, doc: Path, httpx_mock: HTTPXMock, capsys: pytest.CaptureFixture[str]
) -> None:
    _mock_token(httpx_mock)
    httpx_mock.add_response(
        method="GET",
        url=f"{API}/collections",
        json=[
            {"id": COLL_B, "name": "Zeta", "has_linked_drive_folder": False},
            {"id": COLL_A, "name": "Alfa", "has_linked_drive_folder": False},
        ],
    )
    _mock_formats(httpx_mock, COLL_A)
    _mock_upload(httpx_mock, COLL_A)

    seed.main([str(doc)])

    uploads = _upload_requests(httpx_mock)
    assert [str(u.url) for u in uploads] == [f"{API}/collections/{COLL_A}/sources/upload"]
    out = capsys.readouterr().out
    assert "Alfa" in out and COLL_A in out


def test_without_any_accessible_collection_exits_with_error(
    seed: ModuleType, doc: Path, httpx_mock: HTTPXMock
) -> None:
    _mock_token(httpx_mock)
    httpx_mock.add_response(method="GET", url=f"{API}/collections", json=[])

    with pytest.raises(SystemExit) as exc:
        seed.main([str(doc)])

    assert exc.value.code not in (0, None)
    assert _upload_requests(httpx_mock) == []


def test_rejects_an_extension_the_server_does_not_list(
    seed: ModuleType, tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    pdf = tmp_path / "manual.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    _mock_token(httpx_mock)
    _mock_formats(httpx_mock, COLL_A)  # only .md and .txt

    with pytest.raises(SystemExit) as exc:
        seed.main(["--collection-id", COLL_A, str(pdf)])

    assert ".pdf" in str(exc.value.code)
    assert _upload_requests(httpx_mock) == []


def test_sends_multipart_with_name_content_type_and_file(
    seed: ModuleType, doc: Path, httpx_mock: HTTPXMock
) -> None:
    _mock_token(httpx_mock)
    _mock_formats(httpx_mock, COLL_A)
    _mock_upload(httpx_mock, COLL_A)

    seed.main(["--collection-id", COLL_A, str(doc)])

    (upload,) = _upload_requests(httpx_mock)
    assert upload.headers["Content-Type"].startswith("multipart/form-data; boundary=")
    body = upload.read()
    assert b'name="name"\r\n\r\nguia\r\n' in body
    # The content_type comes from the server's /formats entry for ".md".
    assert b'name="content_type"\r\n\r\ntext/markdown\r\n' in body
    assert b'name="file"; filename="guia.md"' in body
    assert b"Contenido de prueba." in body


def test_duplicate_name_409_is_skipped_not_fatal(
    seed: ModuleType, doc: Path, httpx_mock: HTTPXMock, capsys: pytest.CaptureFixture[str]
) -> None:
    """Re-running the demo ingest must not fail on documents already uploaded."""
    _mock_token(httpx_mock)
    _mock_formats(httpx_mock, COLL_A)
    httpx_mock.add_response(
        method="POST",
        url=f"{API}/collections/{COLL_A}/sources/upload",
        status_code=409,
        json={"title": "Duplicate source name", "existing_source_id": "s-0"},
    )

    seed.main(["--collection-id", COLL_A, str(doc)])

    assert "ya existe" in capsys.readouterr().out
