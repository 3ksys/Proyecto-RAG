"""Ingest local files into the RAG pipeline — alta + upload to MinIO (local dev only).

WHAT IT DOES (per file)
-----------------------
1. ``POST /projects/{project_id}/sources`` → creates the Source row (status=queued)
   and enqueues the ingest job. Returns a fresh ``source_id`` (uuid4, server-side).
2. Uploads the file to MinIO at key ``{org_id}/{source_id}/{filename}`` — EXACTLY
   where the worker will look for it (the worker derives this key, see
   ``infrastructure/workers/ingest.py``).

THE CHICKEN-AND-EGG (why the worker must be OFF)
------------------------------------------------
``source_id`` is generated server-side and only known AFTER the POST, but the job is
enqueued immediately. If the worker were running it would pick the job up before the
file is in MinIO → StorageError → Source 'failed'. So: keep the worker OFF, run this
script, THEN start the worker. The job waits in Valkey; when the worker boots it finds
the file already uploaded. This script does NOT start the worker.

WHAT IT DOES NOT DO
-------------------
Parse / chunk / embed — that's the worker. This only stages alta + raw object.
org_id / project_id are read FROM THE TOKEN (not hardcoded) so the MinIO key always
matches the tenant the worker will use.

RUN  (worker OFF)
-----------------
    cd apps/backend
    # port-forwards needed: task pf:keycloak (8080), task pf:minio (9000)
    uv run --env-file .env python scripts/seed_source.py ./guia.txt ./manual.pdf

    # then start the worker so it processes the queued jobs:
    uv run --env-file .env arq mobeats_kb.infrastructure.workers.main.WorkerSettings

    # or via Taskfile:
    task backend:seed:source -- ./guia.txt ./manual.pdf
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import sys
from pathlib import Path
from typing import Any

import boto3
import httpx

# Windows consoles default to cp1252, which raises UnicodeEncodeError on non-ASCII
# output. Force UTF-8 so prints never crash the script.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

# content_type per extension. The ParserFactory maps content_type → parser:
#   application/pdf → pypdf · DOCX MIME → python-docx · text/plain → charset-normalizer.
# .md has no dedicated parser → sent as text/plain (TxtParser reads any text).
_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
CONTENT_TYPES: dict[str, str] = {
    ".txt": "text/plain",
    ".md": "text/plain",
    ".pdf": "application/pdf",
    ".docx": _DOCX_MIME,
}

# Keycloak dev defaults (local realm — throwaway). Overridable via env.
KC_CLIENT_ID = os.environ.get("KC_CLIENT_ID", "mobeats-frontend")
KC_USERNAME = os.environ.get("KC_USERNAME", "analyst-local")
KC_PASSWORD = os.environ.get("KC_PASSWORD", "analyst-local-dev")
API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")


def _token_url() -> str:
    issuer = os.environ.get("OIDC_ISSUER", "http://localhost:8080/realms/mobeats")
    return f"{issuer.rstrip('/')}/protocol/openid-connect/token"


def _decode_jwt_claims(token: str) -> dict[str, Any]:
    """Decode the JWT payload WITHOUT verifying the signature (we trust our own Keycloak).

    Used only to read org_id / project_ids so the MinIO key matches the tenant the
    worker will use. Never use this for auth decisions — the backend verifies the
    signature; this is a local convenience.
    """
    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)  # pad to a multiple of 4
        return json.loads(base64.urlsafe_b64decode(payload_b64))
    except (IndexError, binascii.Error, json.JSONDecodeError, UnicodeDecodeError) as exc:
        sys.exit(f"ERROR: no pude decodificar el token JWT ({exc}).")


def _get_token() -> str:
    try:
        resp = httpx.post(
            _token_url(),
            data={
                "client_id": KC_CLIENT_ID,
                "grant_type": "password",
                "username": KC_USERNAME,
                "password": KC_PASSWORD,
            },
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        sys.exit(
            f"ERROR: no pude pedir el token a Keycloak ({exc}).\n"
            "¿Levantaste el port-forward?  →  task pf:keycloak"
        )
    if resp.status_code != 200:
        sys.exit(
            f"ERROR: Keycloak devolvió {resp.status_code} al pedir el token:\n{resp.text}\n"
            "Verificá que el realm 'mobeats' esté importado y el user analyst-local sembrado."
        )
    return str(resp.json()["access_token"])


def _content_type_for(path: Path) -> str:
    ext = path.suffix.lower()
    ct = CONTENT_TYPES.get(ext)
    if ct is None:
        supported = ", ".join(sorted(CONTENT_TYPES))
        sys.exit(
            f"ERROR: extensión '{ext}' no soportada para '{path.name}'.\n"
            f"Tipos soportados: {supported}"
        )
    return ct


def _s3_client() -> Any:
    endpoint = os.environ.get("STORAGE_ENDPOINT_URL")
    if not endpoint:
        sys.exit("ERROR: STORAGE_ENDPOINT_URL no está seteada (esperaba http://localhost:9000).")
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=os.environ.get("STORAGE_ACCESS_KEY"),
        aws_secret_access_key=os.environ.get("STORAGE_SECRET_KEY"),
        region_name=os.environ.get("STORAGE_REGION", "us-east-1"),
    )


def _create_source(token: str, project_id: str, name: str, filename: str, content_type: str) -> str:
    url = f"{API_BASE_URL.rstrip('/')}/projects/{project_id}/sources"
    body = {
        "name": name,
        "config": {"type": "manual", "filename": filename, "content_type": content_type},
    }
    resp = httpx.post(
        url,
        json=body,
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0,
    )
    if resp.status_code != 201:
        hint = ""
        if resp.status_code == 500:
            hint = "\n¿Sembraste el tenant?  →  python scripts/seed_tenant.py  (FK org/project)"
        sys.exit(f"ERROR: POST /sources devolvió {resp.status_code}:\n{resp.text}{hint}")
    return str(resp.json()["source_id"])


def main() -> None:
    p = argparse.ArgumentParser(
        description="Ingest local files into the RAG (alta + upload a MinIO). WORKER OFF.",
    )
    p.add_argument("files", nargs="+", help="Archivos a ingestar (.txt .md .pdf .docx)")
    args = p.parse_args()

    paths = [Path(f) for f in args.files]
    missing = [str(pth) for pth in paths if not pth.is_file()]
    if missing:
        sys.exit("ERROR: no encontré estos archivos:\n  " + "\n  ".join(missing))

    token = _get_token()
    claims = _decode_jwt_claims(token)
    org_id = str(claims.get("org_id", ""))
    project_ids = claims.get("project_ids") or []
    if not org_id or not project_ids:
        sys.exit(
            "ERROR: el token no trae org_id/project_ids.\n"
            "Revisá los mappers del realm (charts/mobeats-kb/realm/mobeats-realm.json)."
        )
    project_id = str(project_ids[0])
    bucket = os.environ.get("STORAGE_BUCKET_RAW", "mobeats-kb-raw")
    s3 = _s3_client()

    print(f"Tenant del token →  org_id={org_id}  project_id={project_id}")
    print(f"Ingestando {len(paths)} archivo(s)...\n")

    for path in paths:
        content_type = _content_type_for(path)
        source_id = _create_source(token, project_id, path.stem, path.name, content_type)
        key = f"{org_id}/{source_id}/{path.name}"
        try:
            s3.upload_file(str(path), bucket, key)
        except Exception as exc:  # noqa: BLE001 — boto raises many concrete types
            sys.exit(
                f"ERROR: subí el alta pero falló el upload a MinIO ({exc}).\n"
                f"  bucket={bucket} key={key}\n"
                "¿Levantaste el port-forward?  →  task pf:minio"
            )
        print(f"  ✓ {path.name}")
        print(f"      source_id = {source_id}")
        print(f"      s3://{bucket}/{key}  ({content_type})")

    print("\nListo. Las fuentes quedaron 'queued' y el raw está en MinIO.")
    print("Ahora arrancá el worker para que las procese (parse → chunk → embed → index):")
    print("    uv run --env-file .env arq mobeats_kb.infrastructure.workers.main.WorkerSettings")


if __name__ == "__main__":
    main()
