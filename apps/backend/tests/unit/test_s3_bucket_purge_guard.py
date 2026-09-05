"""Unit: la re-verificacion final de `purge_s3_bucket` — el guard del fallo MUDO.

POR QUE ESTE ARCHIVO EXISTE, Y COMO APARECIO
---------------------------------------------
Lo encontro la mutacion, no la suite. Con `tests/integration/test_reset_dev_wipe.py`
verde de punta a punta, el mutante que cambia

    if leftover.total_entries:   ->   if False:

**sobrevivia**: ningun test leia esa rama. O sea que el chequeo que existe
precisamente para que un purgado incompleto NO se declare exitoso podia borrarse
sin que nada se pusiera rojo — que es la definicion de guard verde por
coincidencia.

Los tests de integracion no podian atraparlo: contra un MinIO real el purgado
siempre termina vacio, asi que la rama del error nunca se ejercita. Reproducir el
fallo requiere un cliente que ACEPTE el borrado y no borre — Object Lock, o un
rol sin `s3:DeleteObjectVersion`, que es exactamente el caso que este repo puede
tener en dev si el rol IRSA del reset no esta aplicado todavia. Un fake lo
reproduce en milisegundos y sin infraestructura.
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.infrastructure.adapters.storage.s3_bucket_purge import (
    S3Inventory,
    purge_s3_bucket,
    s3_inventory,
)


class _FakePaginator:
    def __init__(self, pages: list[dict[str, Any]]) -> None:
        self._pages = pages

    def paginate(self, **_kwargs: Any) -> list[dict[str, Any]]:
        return self._pages


class _FakeS3:
    """Cliente S3 minimo: sirve versiones y registra los borrados.

    ``honour_deletes=False`` reproduce el caso que importa: la API **acepta** el
    `delete_objects` (no lanza) y el objeto sigue ahi. Es lo que pasa con Object
    Lock o con un rol al que le falta `s3:DeleteObjectVersion` sobre algunas
    claves — y es indistinguible de un exito si nadie vuelve a mirar.
    """

    def __init__(self, entries: list[tuple[str, str, int]], *, honour_deletes: bool = True) -> None:
        self._versions = [
            {"Key": key, "VersionId": vid, "Size": size} for key, vid, size in entries
        ]
        self._honour_deletes = honour_deletes
        self.delete_calls: list[list[dict[str, str]]] = []

    def get_paginator(self, name: str) -> _FakePaginator:
        assert name == "list_object_versions", (
            "el purgado DEBE enumerar por version: `list_objects_v2` no ve las "
            "versiones anteriores ni los delete markers"
        )
        return _FakePaginator([{"Versions": list(self._versions), "DeleteMarkers": []}])

    def delete_objects(self, *, Bucket: str, Delete: dict[str, Any]) -> dict[str, Any]:  # noqa: N803 - firma de boto3
        assert Bucket
        self.delete_calls.append(list(Delete["Objects"]))
        if self._honour_deletes:
            removed = {(o["Key"], o["VersionId"]) for o in Delete["Objects"]}
            self._versions = [
                v for v in self._versions if (v["Key"], v["VersionId"]) not in removed
            ]
        return {}


def test_purge_raises_when_the_bucket_is_not_empty_afterwards() -> None:
    """EL guard: si despues de borrar queda algo, NO se declara exito.

    Este es el test que mata al mutante sobreviviente. Sin el, `if
    leftover.total_entries:` se puede reemplazar por `if False:` y la suite queda
    verde mientras el vaciado reporta OK sobre un bucket lleno.
    """
    client = _FakeS3([("org/src/a.md", "v1", 10)], honour_deletes=False)

    with pytest.raises(RuntimeError, match="dejo 1 entradas"):
        purge_s3_bucket(client, "mobeats-kb-dev-raw")

    assert client.delete_calls, "el purgado si intento borrar — lo que fallo fue el efecto"


def test_purge_error_names_what_to_look_at() -> None:
    """Un guard que falla sin decir por donde empezar cuesta una guardia entera."""
    client = _FakeS3([("org/src/a.md", "v1", 10)], honour_deletes=False)

    with pytest.raises(RuntimeError) as excinfo:
        purge_s3_bucket(client, "mobeats-kb-dev-raw")

    message = str(excinfo.value)
    assert "mobeats-kb-dev-raw" in message
    assert "DeleteObjectVersion" in message, (
        "el permiso IAM que falta es la causa mas probable y tiene que estar nombrada"
    )


def test_purge_returns_the_number_of_entries_removed_when_it_really_empties() -> None:
    client = _FakeS3([("a", "v1", 1), ("a", "v2", 2), ("b", "v1", 3)])
    assert purge_s3_bucket(client, "bucket") == 3
    assert s3_inventory(client, "bucket") == S3Inventory(
        versions=0, delete_markers=0, bytes_stored=0
    )


def test_purge_deletes_by_version_id_not_by_key() -> None:
    """Borrar sin `VersionId` en un bucket versionado escribe un delete marker.

    O sea que el purgado parece exitoso (`list_objects_v2` deja de ver la clave)
    y los bytes siguen facturandose. La asercion mira la forma EXACTA del pedido.
    """
    client = _FakeS3([("org/src/a.md", "v1", 10), ("org/src/a.md", "v2", 20)])
    purge_s3_bucket(client, "bucket")

    sent = [entry for call in client.delete_calls for entry in call]
    assert {e["VersionId"] for e in sent} == {"v1", "v2"}
    assert all("VersionId" in e for e in sent)


def test_inventory_sums_bytes_across_every_version_not_only_the_current_one() -> None:
    client = _FakeS3([("a", "v1", 10), ("a", "v2", 25)])
    assert s3_inventory(client, "bucket") == S3Inventory(
        versions=2, delete_markers=0, bytes_stored=35
    )
