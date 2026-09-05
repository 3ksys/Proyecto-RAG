"""Inventario y purgado de un bucket S3 VERSIONADO — operacion, no camino de request.

POR QUE VIVE ACA Y NO EN `infrastructure/ops/`
-----------------------------------------------
Lo consume `mobeats_kb.infrastructure.ops.reset_dev` (el vaciado de dev), pero el
codigo es puro S3, asi que va donde ya vive el resto de S3. La regla del repo es
que `boto3`/`aioboto3`/`botocore` SOLO se importan en los adaptadores que hablan
con AWS —`adapters/storage`, `adapters/search`, `adapters/embedding`— y hay un
test que lo verifica por AST (`test_boto_not_imported_outside_adapter`), ademas
del contrato de import-linter.

Ese test atrapo la primera version de este codigo, que importaba `boto3` desde
`infrastructure/ops/`. La respuesta correcta no era agregar `ops` a la lista de
directorios permitidos —eso hubiera ensanchado el guard para acomodar el codigo—
sino mover el codigo a donde el guard ya decia que tenia que estar.

POR QUE `boto3` SINCRONO Y NO EL `aioboto3` DEL ADAPTER
--------------------------------------------------------
`S3StorageAdapter` es async porque lo usa el pipeline de ingesta, donde bloquear
el event loop cuesta throughput. Esto corre en un Job de una sola pasada que no
hace nada mas en paralelo: la version sincrona del paginador es mas simple de
leer y no tiene ninguna desventaja en ese contexto. La restriccion que importa
—donde se puede importar el SDK— se respeta igual.

QUE PROBLEMA RESUELVE, MEDIDO
------------------------------
El bucket raw se crea con `versioning = { enabled = true }`
(`infra/terraform/modules/data/s3.tf`). En un bucket versionado, borrar sin
`VersionId` NO borra: escribe un **delete marker**. Medido contra MinIO con
versioning, despues de un `put_object` + `delete_object`:

    list_objects_v2        -> 0 objetos          (parece limpio)
    list_object_versions   -> 1 version + 1 delete marker  (los bytes siguen ahi)

O sea que un purgado escrito con `list_objects_v2` reporta exito sobre un bucket
que conserva todo el contenido. Por eso aca se enumera con
`list_object_versions`, se borra por `VersionId` (delete markers incluidos) y se
RE-INVENTARIA al final: si queda algo, falla ruidosamente.

IAM
---
Borrar por version es una accion DISTINTA de `s3:DeleteObject`. Hace falta
`s3:DeleteObjectVersion` y `s3:ListBucketVersions`, que el rol del backend NO
tiene ni debe tener: `source-duplicate-detection`
§raw-s3-anterior-se-conserva-siempre apoya un MUST en que el objeto anterior
sobreviva a una sobrescritura, y hoy IAM lo garantiza incluso frente a un bug de
la app. Por eso el Job de vaciado corre con su propio rol
(`aws_iam_role.reset`, `infra/terraform/modules/iam/main.tf`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import boto3

#: `delete_objects` de S3 acepta 1000 claves por request.
_DELETE_BATCH = 1000


@dataclass(frozen=True)
class S3Inventory:
    """Lo que hay en el bucket contado POR VERSION, no por clave visible."""

    versions: int
    delete_markers: int
    bytes_stored: int

    @property
    def total_entries(self) -> int:
        return self.versions + self.delete_markers


def build_s3_client(*, region: str, endpoint_url: str = "") -> Any:
    """Cliente S3 para el Job de vaciado.

    Sin credenciales explicitas: `endpoint_url` vacio significa S3 real y las
    credenciales salen de la cadena default de boto (IRSA en el cluster). Es el
    mismo criterio que `S3StorageAdapter`: inyectar `None` o cadena vacia
    sobreescribiria la cadena y romperia la firma.
    """
    kwargs: dict[str, Any] = {"region_name": region}
    if endpoint_url:
        kwargs["endpoint_url"] = endpoint_url
    return boto3.client("s3", **kwargs)


def s3_inventory(client: Any, bucket: str) -> S3Inventory:
    """Contar POR VERSION, que es lo unico que dice la verdad en un bucket versionado."""
    versions = 0
    delete_markers = 0
    bytes_stored = 0
    for page in client.get_paginator("list_object_versions").paginate(Bucket=bucket):
        for entry in page.get("Versions", []):
            versions += 1
            bytes_stored += int(entry.get("Size", 0))
        delete_markers += len(page.get("DeleteMarkers", []))
    return S3Inventory(versions=versions, delete_markers=delete_markers, bytes_stored=bytes_stored)


def purge_s3_bucket(client: Any, bucket: str) -> int:
    """Borrar TODA version y TODO delete marker, y verificar que quedo vacio.

    La verificacion final existe porque el modo de falla es MUDO: sin ella, un
    purgado incompleto —por Object Lock, por falta de `s3:DeleteObjectVersion`,
    por una pagina que no se recorrio— sale con exito y deja los bytes.
    """
    removed = 0
    batch: list[dict[str, str]] = []

    def flush() -> None:
        nonlocal removed, batch
        if not batch:
            return
        client.delete_objects(Bucket=bucket, Delete={"Objects": batch, "Quiet": True})
        removed += len(batch)
        batch = []

    for page in client.get_paginator("list_object_versions").paginate(Bucket=bucket):
        for entry in page.get("Versions", []) + page.get("DeleteMarkers", []):
            batch.append({"Key": entry["Key"], "VersionId": entry["VersionId"]})
            if len(batch) >= _DELETE_BATCH:
                flush()
    flush()

    leftover = s3_inventory(client, bucket)
    if leftover.total_entries:
        raise RuntimeError(
            f"el purgado de s3://{bucket} dejo {leftover.total_entries} entradas "
            f"({leftover.versions} versiones, {leftover.delete_markers} delete markers). "
            "No se declara exito: revisar Object Lock / permisos de DeleteObjectVersion."
        )
    return removed
