"""Unit: el recorte del primer segmento de la ruta relativa (D19, tarea 3.6/3.7).

EL RECORTE VIVE EN EL SERIALIZADOR DE RESPUESTA DEL BACKEND, NO EN EL CLIENTE.
Si se recortara en el frontend, el segmento clasificado igual viajaria dentro
del JSON, o sea que no recortaria nada donde importa. Y no vive en la query
porque la MISMA fila de `drive_file_state` la consumen otros lectores (exportes,
citas) que necesitan el valor completo, y cada uno tendria que acordarse.

El primer segmento ES la carpeta de sensibilidad: mostrarlo filtra la
clasificacion del documento a quien no tiene por que verla.
"""

from __future__ import annotations

import pytest

from mobeats_kb.api.schemas.sources import strip_sensitivity_segment

#: Las tres carpetas de sensibilidad del producto, con su nombre real. El test
#: de abajo las recorre TODAS: fijar solo `Confidencial` dejaria pasar un
#: recorte que casualmente funcione para una sola.
_SENSITIVITY_FOLDERS = ("Publico interno", "Restringido", "Confidencial")


def test_relative_path_response_strips_the_sensitivity_first_segment() -> None:
    """spec `sources-management` ruta-relativa-mostrada-sin-su-primer-segmento."""
    shown = strip_sensitivity_segment("Confidencial/Contratos/acuerdo.docx")

    assert shown == "Contratos/acuerdo.docx"
    assert "Confidencial" not in (shown or "")


@pytest.mark.parametrize("folder", _SENSITIVITY_FOLDERS)
def test_relative_path_response_never_starts_with_a_sensitivity_label(folder: str) -> None:
    """Ninguna de las TRES sensibilidades sobrevive como primer segmento."""
    shown = strip_sensitivity_segment(f"{folder}/Contratos/acuerdo.docx")

    assert shown == "Contratos/acuerdo.docx"
    assert not (shown or "").startswith(folder)


def test_relative_path_response_handles_a_file_at_the_linked_folder_root() -> None:
    """Un archivo en la raiz de la carpeta vinculada muestra solo su nombre.

    Almacenado `Restringido/informe.pdf` -> mostrado `informe.pdf`. El unico
    segmento que se pierde es el clasificado, que es el punto.
    """
    assert strip_sensitivity_segment("Restringido/informe.pdf") == "informe.pdf"


def test_relative_path_response_shows_nothing_for_a_single_segment_path() -> None:
    """Una ruta SIN separador es la carpeta de sensibilidad sola.

    Mostrarla seria publicar exactamente el dato que el recorte existe para
    ocultar, asi que la respuesta es vacia (`None`), nunca ese segmento.
    """
    assert strip_sensitivity_segment("Confidencial") is None


@pytest.mark.parametrize("stored", [None, "", "Confidencial/"])
def test_relative_path_response_has_no_path_to_show(stored: str | None) -> None:
    """Sin fila de Drive, sin ruta, o con una ruta que solo tiene el segmento
    clasificado y un separador colgando: no hay nada mostrable."""
    assert strip_sensitivity_segment(stored) is None
