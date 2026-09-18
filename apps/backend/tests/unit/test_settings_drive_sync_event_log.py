"""Unit: las tres settings de la bitacora de sync de Drive (tarea 4.8).

Lo que se fija NO es el valor por defecto por si mismo —eso lo dice el codigo
una linea mas arriba y assertearlo seria copiarlo— sino las dos propiedades que
un default suelto no tiene:

1. **el nombre de la variable de entorno FUNCIONA**. Pydantic mapea por nombre,
   asi que un `DRIVE_SYNC_EVENTLOG_ENABLED` mal escrito en un manifiesto deja la
   palanca inerte para siempre, sin error de arranque y con todos los tests en
   verde. La unica forma de verlo es setearla y leer el resultado.
2. **el default de pagina no puede pasarse de su propio techo**. Son dos
   settings distintas y nada las ata; el dia que alguien suba el default sin
   mirar el techo, el endpoint valida contra un maximo menor que su propio
   default y rechaza su pedido por omision.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Iterator[None]:
    """``get_settings`` es ``lru_cache``: un env parcheado hay que olvidarlo.

    Sin la mitad de teardown, el ultimo test que toca el entorno filtra sus
    Settings a toda la sesion, incluidos los que no hablan de Drive.
    """
    from mobeats_kb.api import settings as settings_mod

    settings_mod.get_settings.cache_clear()
    yield
    settings_mod.get_settings.cache_clear()


def test_the_event_log_flag_is_on_unless_the_environment_turns_it_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La palanca esta prendida por default y la apaga su variable de entorno.

    Prendida por default porque no habilita ninguna capacidad nueva ni hace una
    sola llamada de red: apaga la observabilidad de una capacidad que ya corre.
    Un default apagado dejaria la bitacora inerte en produccion, que es el
    defecto de la palanca a medias que D25 ya corrigio una vez.
    """
    from mobeats_kb.api import settings as settings_mod

    monkeypatch.delenv("DRIVE_SYNC_EVENT_LOG_ENABLED", raising=False)
    settings_mod.get_settings.cache_clear()
    assert settings_mod.get_settings().drive_sync_event_log_enabled is True

    monkeypatch.setenv("DRIVE_SYNC_EVENT_LOG_ENABLED", "false")
    settings_mod.get_settings.cache_clear()
    assert settings_mod.get_settings().drive_sync_event_log_enabled is False, (
        "un nombre de variable mal escrito deja la palanca inerte sin que nada falle"
    )


def test_the_event_page_default_never_exceeds_its_own_ceiling() -> None:
    """El default de pagina y su techo son DOS settings, y nada las ata.

    Con el default por encima del techo, el endpoint rechaza por validacion el
    mismo pedido que hace cuando el cliente no pide nada — o sea que la pantalla
    no carga y el codigo de los dos lados se ve razonable.
    """
    from mobeats_kb.api.settings import get_settings

    settings = get_settings()

    assert settings.drive_sync_event_page_size >= 1
    assert settings.drive_sync_event_page_size <= settings.drive_sync_event_page_max


def test_the_event_page_bounds_are_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Las dos cotas se pueden mover sin desplegar codigo, y por su propio nombre."""
    from mobeats_kb.api import settings as settings_mod

    monkeypatch.setenv("DRIVE_SYNC_EVENT_PAGE_SIZE", "25")
    monkeypatch.setenv("DRIVE_SYNC_EVENT_PAGE_MAX", "75")
    settings_mod.get_settings.cache_clear()

    settings = settings_mod.get_settings()

    assert settings.drive_sync_event_page_size == 25
    assert settings.drive_sync_event_page_max == 75
