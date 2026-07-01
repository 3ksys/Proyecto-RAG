"""Batch ingest de documentos locales al RAG en AWS dev (Cognito + S3 real).

Por cada archivo: POST /projects/{project_id}/sources (alta + encola el job) → sube el archivo
a S3 en la key {org_id}/{source_id}/{filename} (EXACTAMENTE donde el worker lo busca). NO parsea
ni chunkea: eso lo hace el worker (PDF→pypdf, DOCX→python-docx, TXT→charset-normalizer).

CORRER CON EL WORKER APAGADO (evita la race: el job se encola al instante; si el worker está
prendido puede tomarlo ANTES de que el archivo esté en S3 → NoSuchKey):
    kubectl scale deploy/mobeats-kb-worker --replicas=0 -n mobeats-kb-dev
    python3 apps/backend/scripts/ingest_aws.py ./doc1.pdf ./doc2.docx     # encola + sube todo
    kubectl scale deploy/mobeats-kb-worker --replicas=1 -n mobeats-kb-dev # procesa la cola

DÓNDE: CloudShell (tiene boto3 + creds AWS para S3). El api se alcanza por PORT-FORWARD
(localhost:8000) → NO pasa por el ALB lockeado por IP. Subí los archivos a CloudShell antes
(Actions → Upload file).

ENV:
    ID_TOKEN        token de Cognito (ID token; refrescalo con el REFRESH de ~/smoke.env)
    API_BASE_URL    default http://localhost:8000 (el port-forward)
    STORAGE_BUCKET_RAW  default mobeats-kb-dev-raw
    AWS_REGION      default us-east-1

org_id y project_id salen del TOKEN (no se hardcodean) → la key de S3 matchea el tenant que el
worker usa (claims.project_ids[0]).
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import boto3

# El port-forward del api a veces parpadea/cae a mitad de un batch (RemoteDisconnected). El POST
# se reintenta con backoff; combinado con un port-forward self-healing (loop) el batch sobrevive.
_POST_RETRIES = 4

_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
CONTENT_TYPES: dict[str, str] = {
    ".txt": "text/plain",
    ".md": "text/plain",
    ".pdf": "application/pdf",
    ".docx": _DOCX,
}


def _decode_claims(token: str) -> dict:
    """Decodifica el payload del JWT SIN verificar firma (solo para leer org_id/project_ids)."""
    payload_b64 = token.split(".")[1]
    payload_b64 += "=" * (-len(payload_b64) % 4)
    return json.loads(base64.urlsafe_b64decode(payload_b64))


def main() -> None:
    files = sys.argv[1:]
    if not files:
        sys.exit("Uso: python3 apps/backend/scripts/ingest_aws.py <archivo> [archivo...]")

    token = os.environ.get("ID_TOKEN", "").strip()
    if not token:
        sys.exit(
            "ERROR: falta ID_TOKEN (token de Cognito). Refrescalo con el REFRESH de ~/smoke.env."
        )

    api = os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")
    bucket = os.environ.get("STORAGE_BUCKET_RAW", "mobeats-kb-dev-raw")
    region = os.environ.get("AWS_REGION", "us-east-1")

    try:
        claims = _decode_claims(token)
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"ERROR: no pude decodificar el ID_TOKEN ({exc}).")
    org_id = str(claims.get("org_id", ""))
    project_ids = claims.get("project_ids") or []
    if isinstance(project_ids, str):
        project_ids = [project_ids]
    if not org_id or not project_ids:
        sys.exit(
            "ERROR: el token no trae org_id/project_ids (¿es el ID token con los custom claims?)."
        )
    project_id = str(project_ids[0])

    paths = [Path(f) for f in files]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        sys.exit("ERROR: no encontré: " + ", ".join(missing))

    s3 = boto3.client("s3", region_name=region)
    print(f"tenant: org={org_id} project={project_id}\napi={api}  bucket={bucket}\n")

    ok = 0
    for path in paths:
        ct = CONTENT_TYPES.get(path.suffix.lower())
        if ct is None:
            print(
                f"  SKIP {path.name}: extensión no soportada "
                f"(usá {', '.join(sorted(CONTENT_TYPES))})"
            )
            continue

        body = json.dumps(
            {
                "name": path.stem,
                "config": {"type": "manual", "filename": path.name, "content_type": ct},
            }
        ).encode()
        data: dict | None = None
        last_err: Exception | None = None
        for attempt in range(1, _POST_RETRIES + 1):
            req = urllib.request.Request(  # noqa: S310 - URL fija (port-forward)
                f"{api}/projects/{project_id}/sources",
                data=body,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - URL fija (port-forward)
                    data = json.loads(resp.read())
                break
            except urllib.error.HTTPError as exc:
                # Error HTTP (401/403/422/5xx) → no es transient, no reintentar.
                print(
                    f"  ERROR {path.name}: POST {exc.code} "
                    f"→ {exc.read().decode(errors='replace')[:300]}"
                )
                break
            except (
                urllib.error.URLError,
                http.client.HTTPException,
                ConnectionError,
                TimeoutError,
            ) as exc:
                # Conexión cortada (port-forward parpadeó) → reintentar con backoff.
                last_err = exc
                if attempt < _POST_RETRIES:
                    time.sleep(min(2 * attempt, 8))
        if data is None:
            if last_err is not None:
                print(
                    f"  ERROR {path.name}: conexión falló tras {_POST_RETRIES} intentos "
                    f"({last_err}). ¿El port-forward del api está arriba?"
                )
            continue  # saltear este archivo, seguir con el resto (no tumbar el batch)

        source_id = data.get("source_id")
        if not source_id:
            print(f"  ERROR {path.name}: respuesta sin source_id → {data}")
            continue

        key = f"{org_id}/{source_id}/{path.name}"
        try:
            s3.upload_file(str(path), bucket, key, ExtraArgs={"ContentType": ct})
        except Exception as exc:  # noqa: BLE001 - boto lanza muchos tipos concretos
            print(f"  ERROR {path.name}: alta OK pero falló el upload a S3 ({exc}). key={key}")
            continue

        ok += 1
        print(f"  OK  {path.name} → source_id={source_id}  s3://{bucket}/{key}")

    print(f"\n{ok}/{len(paths)} archivo(s) encolados + subidos. Prendé el worker para procesarlos:")
    print("  kubectl scale deploy/mobeats-kb-worker --replicas=1 -n mobeats-kb-dev")
    print("  kubectl logs -n mobeats-kb-dev deploy/mobeats-kb-worker -f --tail=60")


if __name__ == "__main__":
    main()
