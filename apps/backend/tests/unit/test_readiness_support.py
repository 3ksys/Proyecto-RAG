"""Unit tests for the shared service-readiness helper.

POR QUÉ HACE FALTA
------------------
El runner de CI corre con `network_mode = "host"`, así que el health check propio
de GitLab NO funciona: muere con "host type networking can't be used with links" y
marca los services como "probably didn't start properly" aunque hayan arrancado
bien (confirmado en el pipeline #7640, donde los cuatro respondieron por localhost).

Consecuencia: GitLab NO garantiza que un service esté listo cuando arranca el
script. La única garantía es que las fixtures esperen por su cuenta.

POR QUÉ EL PRESUPUESTO ES TIEMPO Y NO INTENTOS
----------------------------------------------
Medido contra un endpoint caído: una sonda de boto3 tarda ~5s por intento (hay
overhead fijo de botocore además del connect_timeout), mientras que un ping a
Valkey sobre un puerto cerrado vuelve en microsegundos. Con un presupuesto en
"intentos", el mismo número significa 30s para uno y 2.5 MINUTOS para el otro —
y el job queda colgado en vez de fallar rápido. Un deadline en segundos es la
única unidad que se comporta igual para las dos.
"""

from __future__ import annotations

import pytest

from tests.support.readiness import wait_until_ready


class _FakeClock:
    """Reloj monótono controlado, para no depender de dormir de verdad."""

    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_returns_immediately_when_already_ready() -> None:
    """Camino feliz: una sola consulta, sin dormir."""
    clock = _FakeClock()
    calls = {"n": 0}

    def probe() -> bool:
        calls["n"] += 1
        return True

    wait_until_ready(
        probe, what="algo", timeout=30.0, delay=1.0, sleep=clock.sleep, monotonic=clock.monotonic
    )
    assert calls["n"] == 1
    assert clock.now == 0.0


def test_retries_until_the_probe_succeeds() -> None:
    """Un servicio arrancando debe tolerarse."""
    clock = _FakeClock()
    calls = {"n": 0}

    def probe() -> bool:
        calls["n"] += 1
        return calls["n"] >= 3

    wait_until_ready(
        probe, what="valkey", timeout=30.0, delay=0.5, sleep=clock.sleep, monotonic=clock.monotonic
    )
    assert calls["n"] == 3
    assert clock.now == pytest.approx(1.0)  # dos esperas de 0.5


def test_a_probe_that_raises_counts_as_not_ready() -> None:
    """Mientras un servicio arranca, conectar TIRA error: es "todavía no", no una falla."""
    clock = _FakeClock()
    calls = {"n": 0}

    def probe() -> bool:
        calls["n"] += 1
        if calls["n"] < 2:
            raise ConnectionRefusedError("aún no escucha")
        return True

    wait_until_ready(
        probe, what="minio", timeout=30.0, delay=0.1, sleep=clock.sleep, monotonic=clock.monotonic
    )
    assert calls["n"] == 2


def test_respects_the_time_budget_with_a_slow_probe() -> None:
    """EL caso que motivó el cambio: una sonda lenta no debe desbordar el deadline.

    Sonda de 5s + delay de 1s = 6s por ciclo. Con 20s de presupuesto entran 4
    consultas, no 20 — que es lo que habría hecho un presupuesto en intentos.
    """
    clock = _FakeClock()
    calls = {"n": 0}

    def slow_probe() -> bool:
        calls["n"] += 1
        clock.now += 5.0  # la sonda misma consume del presupuesto
        return False

    with pytest.raises(RuntimeError):
        wait_until_ready(
            slow_probe,
            what="minio",
            timeout=20.0,
            delay=1.0,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        )
    assert calls["n"] == 4
    assert clock.now <= 26.0  # no se pasa mucho del deadline


def test_always_probes_at_least_once() -> None:
    """Con timeout 0 igual hay una consulta: si ya está listo, no debe fallar."""
    clock = _FakeClock()
    calls = {"n": 0}

    def probe() -> bool:
        calls["n"] += 1
        return True

    wait_until_ready(
        probe, what="x", timeout=0.0, delay=1.0, sleep=clock.sleep, monotonic=clock.monotonic
    )
    assert calls["n"] == 1


def test_gives_up_loudly_naming_the_service_and_the_budget() -> None:
    """Un servicio caído tiene que fallar con un mensaje que diga qué y cuánto esperó."""
    clock = _FakeClock()
    with pytest.raises(RuntimeError, match="minio") as excinfo:
        wait_until_ready(
            lambda: False,
            what="minio",
            timeout=5.0,
            delay=1.0,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        )
    assert "5" in str(excinfo.value)  # el presupuesto


def test_surfaces_the_last_error_when_giving_up() -> None:
    """Sin la causa real, un timeout de readiness es indebuggeable."""
    clock = _FakeClock()

    def probe() -> bool:
        raise ConnectionRefusedError("connection refused en 6379")

    with pytest.raises(RuntimeError, match="connection refused en 6379"):
        wait_until_ready(
            probe,
            what="valkey",
            timeout=2.0,
            delay=1.0,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        )
