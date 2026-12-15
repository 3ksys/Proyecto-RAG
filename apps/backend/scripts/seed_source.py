"""Ingest local files into a collection through the public upload API (local dev).

WHAT IT DOES
------------
1. Gets a token from Keycloak with the password grant (``mobeats-frontend``
   client, direct grants enabled in the local realm) for ``analyst-local``.
2. Picks the target collection: ``--collection-id`` if given; otherwise
   ``GET /collections`` and the FIRST one by name (printed, so it is never a
   silent choice).
3. Reads ``GET /collections/{id}/sources/formats`` and validates every file's
   extension against what THE SERVER accepts — no hardcoded list here, so a new
   parser shows up without touching this script.
4. Per file: ``POST /collections/{id}/sources/upload`` (multipart: ``name``,
   ``content_type``, ``file``). The API stores the raw object, creates the
   Source row and enqueues the ingest job, in that order — the worker can stay
   ON. A ``409`` (a source with that name already exists) is reported and
   skipped, so re-running the script is safe.

WHAT IT DOES NOT DO
-------------------
Parse / chunk / embed — that's the worker. It does not touch MinIO or Postgres
directly: everything goes through the API, with the same RBAC as the web UI
(the user must be an Admin — ``bootstrap_admin.py``).

REQUIREMENTS
------------
- The API reachable at ``API_BASE_URL`` (default ``http://localhost:8000``) and
  Keycloak at ``OIDC_ISSUER`` (default ``http://localhost:8080/realms/mobeats``).
  In the local cluster: ``task pathb:pf`` (or ``task demo:up``) forwards both.
- ``analyst-local@mobeats.test`` bootstrapped as Admin and the access matrix
  seeded (``task demo:bootstrap`` does both).

RUN
---
    cd apps/backend
    uv run python scripts/seed_source.py demo-docs/*.md
    uv run python scripts/seed_source.py --collection-id <uuid> ./guia.txt ./manual.pdf

    # or via Taskfile (from the repo root):
    task backend:seed:source -- ./guia.txt
    task demo:ingest -- ./apps/backend/demo-docs/*.md

ENV OVERRIDES
-------------
``API_BASE_URL``, ``OIDC_ISSUER``, ``KC_CLIENT_ID``, ``KC_USERNAME``,
``KC_PASSWORD`` (local realm defaults — throwaway credentials).
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx

# Windows consoles default to cp1252, which raises UnicodeEncodeError on non-ASCII
# output. Force UTF-8 so prints never crash the script.
try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
except (AttributeError, ValueError):
    pass

_TIMEOUT = 60.0


def _api_base() -> str:
    return os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")


def _token_url() -> str:
    issuer = os.environ.get("OIDC_ISSUER", "http://localhost:8080/realms/mobeats")
    return f"{issuer.rstrip('/')}/protocol/openid-connect/token"


def get_token(client: httpx.Client) -> str:
    try:
        resp = client.post(
            _token_url(),
            data={
                "client_id": os.environ.get("KC_CLIENT_ID", "mobeats-frontend"),
                "grant_type": "password",
                "username": os.environ.get("KC_USERNAME", "analyst-local"),
                "password": os.environ.get("KC_PASSWORD", "analyst-local-dev"),
                "scope": "openid email profile",
            },
        )
    except httpx.HTTPError as exc:
        sys.exit(
            f"ERROR: no se pudo pedir el token a Keycloak ({exc}).\n"
            "¿Está activo el port-forward de Keycloak?  →  task pathb:pf"
        )
    if resp.status_code != 200:
        sys.exit(
            f"ERROR: Keycloak devolvió {resp.status_code} al pedir el token:\n{resp.text}\n"
            "Verifique que el realm 'mobeats' esté importado y el usuario analyst-local exista."
        )
    return str(resp.json()["access_token"])


def _get(client: httpx.Client, token: str, path: str) -> Any:
    url = f"{_api_base()}{path}"
    try:
        resp = client.get(url, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as exc:
        sys.exit(
            f"ERROR: no se pudo llamar a {url} ({exc}).\n"
            "¿Está activo el port-forward de la API?  →  task pathb:pf"
        )
    if resp.status_code != 200:
        hint = ""
        if resp.status_code in (401, 403):
            hint = (
                "\nEl usuario no está dado de alta como Admin. Ejecute bootstrap_admin.py "
                "(task demo:bootstrap lo hace)."
            )
        sys.exit(f"ERROR: GET {path} devolvió {resp.status_code}:\n{resp.text}{hint}")
    return resp.json()


def pick_collection(client: httpx.Client, token: str, collection_id: str | None) -> tuple[str, str]:
    """Return ``(id, name)`` of the target collection."""
    if collection_id:
        return collection_id, collection_id
    collections = _get(client, token, "/collections")
    if not collections:
        sys.exit(
            "ERROR: el usuario no tiene ninguna colección accesible.\n"
            "Siembre la matriz de accesos y el admin (task demo:bootstrap)."
        )
    first = sorted(collections, key=lambda c: (str(c["name"]), str(c["id"])))[0]
    return str(first["id"]), str(first["name"])


def fetch_extension_map(client: httpx.Client, token: str, collection_id: str) -> dict[str, str]:
    """Map ``.ext`` -> content_type from the server's supported formats."""
    body = _get(client, token, f"/collections/{collection_id}/sources/formats")
    mapping: dict[str, str] = {}
    for fmt in body.get("formats", []):
        for ext in fmt.get("extensions", []):
            mapping.setdefault(str(ext).lower(), str(fmt["content_type"]))
    return mapping


def content_type_for(path: Path, ext_map: dict[str, str]) -> str:
    ext = path.suffix.lower()
    content_type = ext_map.get(ext)
    if content_type is None:
        supported = ", ".join(sorted(ext_map)) or "(ninguna)"
        sys.exit(
            f"ERROR: extensión '{ext}' no soportada por el servidor para '{path.name}'.\n"
            f"Extensiones soportadas: {supported}"
        )
    return content_type


def upload(
    client: httpx.Client, token: str, collection_id: str, path: Path, content_type: str
) -> str | None:
    """Upload one file. Returns the source_id, or None when the name already exists."""
    url = f"{_api_base()}/collections/{collection_id}/sources/upload"
    with path.open("rb") as fh:
        try:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {token}"},
                data={"name": path.stem, "content_type": content_type},
                files={"file": (path.name, fh, content_type)},
            )
        except httpx.HTTPError as exc:
            sys.exit(f"ERROR: falló el upload de '{path.name}' ({exc}).")
    if resp.status_code == 409:
        return None
    if resp.status_code != 201:
        sys.exit(f"ERROR: POST /sources/upload devolvió {resp.status_code}:\n{resp.text}")
    return str(resp.json()["source_id"])


def main(argv: Sequence[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Ingesta archivos locales en una colección vía la API de upload.",
    )
    p.add_argument("files", nargs="+", help="Archivos a ingestar")
    p.add_argument(
        "--collection-id",
        help="UUID de la colección destino. Si se omite, se usa la primera por nombre.",
    )
    args = p.parse_args(argv)

    paths = [Path(f) for f in args.files]
    missing = [str(pth) for pth in paths if not pth.is_file()]
    if missing:
        sys.exit("ERROR: no se encontraron estos archivos:\n  " + "\n  ".join(missing))

    with httpx.Client(timeout=_TIMEOUT) as client:
        token = get_token(client)
        collection_id, collection_name = pick_collection(client, token, args.collection_id)
        print(f"Colección destino → {collection_name}  (id={collection_id})")

        ext_map = fetch_extension_map(client, token, collection_id)
        # Validate EVERY file before uploading ANY: a bad extension aborts cleanly.
        typed = [(path, content_type_for(path, ext_map)) for path in paths]

        print(f"Ingestando {len(typed)} archivo(s)...\n")
        for path, content_type in typed:
            source_id = upload(client, token, collection_id, path, content_type)
            if source_id is None:
                print(f"  = {path.name}: ya existe una fuente con ese nombre, se omite")
            else:
                print(f"  ✓ {path.name}  ({content_type})  source_id={source_id}")

    print("\nListo. Las fuentes quedaron en cola; el worker las procesa")
    print("(parse → chunk → embed → index). Progreso en la UI o en los logs del worker.")


if __name__ == "__main__":
    main()
