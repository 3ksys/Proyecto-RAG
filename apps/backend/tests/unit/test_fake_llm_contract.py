"""Contract tests for the shared `_FakeLLM` test double (tests/conftest.py).

WHY THIS FILE EXISTS
--------------------
`_FakeLLM` is DUCK-TYPED: it does not subclass `LLMPort`, so it inherits nothing —
including `LLMPort.generate_with_usage`, which has a concrete default implementation.
When the generator node moved to `generate_with_usage` (B8-usage), the other fakes
were updated but this shared one was not, and 7 integration tests in
`test_query_endpoint.py` started failing with:

    AttributeError: '_FakeLLM' object has no attribute 'generate_with_usage'

Nobody noticed because the integration suite never ran in CI (it skipped silently
for lack of a Docker daemon — see tests/support/integration_gate.py).

The first test below is the REGRESSION GUARD: it derives the port surface
dynamically, so the next method added to `LLMPort` fails here — in a fast unit
test — instead of silently breaking whichever integration test happens to use it.
"""

from __future__ import annotations

import inspect
from typing import TYPE_CHECKING

from mobeats_kb.ports.llm_port import LLMPort, LLMResult

if TYPE_CHECKING:
    from collections.abc import Callable


def _public_port_methods() -> set[str]:
    """Public callables declared on LLMPort, derived at runtime (not hardcoded)."""
    return {name for name, _ in inspect.getmembers(LLMPort, callable) if not name.startswith("_")}


def test_shared_fake_subclasses_the_port(fake_llm: Callable[..., object]) -> None:
    """EL fix estructural: el fake HEREDA de LLMPort, no lo duck-typea.

    Mientras era duck-typed, cada método nuevo del puerto podía driftear en silencio —
    y así fue: `generate_with_usage` faltó en 3 fakes y rompió 7 tests de integración
    sin que nadie lo viera. Heredando, Python exige los métodos abstractos al instanciar
    y los concretos (como generate_with_usage) se reciben gratis. El bug deja de ser
    posible en vez de quedar cubierto por un test que hay que acordarse de correr.
    """
    assert isinstance(fake_llm(), LLMPort)


def test_generate_signature_accepts_the_ports_positional_call(
    fake_llm: Callable[..., object],
) -> None:
    """El default del puerto llama `self.generate(system, messages, max_tokens, temperature)`
    POSICIONALMENTE. Un fake con `(self, system, messages, **kwargs)` explota con TypeError
    al heredarlo. Esta es la trampa concreta al pasar de duck-typing a herencia.
    """
    import inspect

    params = list(inspect.signature(fake_llm().generate).parameters)  # type: ignore[attr-defined]
    assert params[:4] == ["system", "messages", "max_tokens", "temperature"]


def test_the_port_surface_is_not_empty() -> None:
    """Guard the guard: a broken reflection helper must not vacuously pass."""
    assert "generate" in _public_port_methods()
    assert "generate_with_usage" in _public_port_methods()


def test_fake_llm_implements_the_full_llm_port_surface(fake_llm: Callable[..., object]) -> None:
    """Every public LLMPort method must exist on the fake.

    This is what would have caught the `generate_with_usage` gap immediately.
    """
    fake = fake_llm()
    missing = {name for name in _public_port_methods() if not hasattr(fake, name)}
    assert not missing, f"_FakeLLM is missing LLMPort methods: {sorted(missing)}"


async def test_generate_with_usage_returns_an_llm_result(fake_llm: Callable[..., object]) -> None:
    """The generator node reads `.text` off the result, so it must be an LLMResult."""
    fake = fake_llm(generate_return="respuesta con usage")
    result = await fake.generate_with_usage(  # type: ignore[attr-defined]
        system="sys",
        messages=[{"role": "user", "content": "hola"}],
    )
    assert isinstance(result, LLMResult)
    assert result.text == "respuesta con usage"


async def test_generate_with_usage_reports_no_tokens(fake_llm: Callable[..., object]) -> None:
    """Mirror LLMPort's default: a fake cannot invent usage metadata.

    The generator only adds the "usage" key when `input_tokens is not None`, so
    leaving these None keeps the fake on the no-usage branch — deterministically.
    """
    fake = fake_llm()
    result = await fake.generate_with_usage(  # type: ignore[attr-defined]
        system="sys", messages=[{"role": "user", "content": "hola"}]
    )
    assert result.model is None
    assert result.input_tokens is None
    assert result.output_tokens is None


async def test_generate_with_usage_is_recorded_in_calls(fake_llm: Callable[..., object]) -> None:
    """Consistent with generate/stream/generate_tool, so graph tests can assert order."""
    fake = fake_llm()
    await fake.generate_with_usage(  # type: ignore[attr-defined]
        system="sys-prompt", messages=[{"role": "user", "content": "hola"}]
    )
    recorded = [call for call in fake.calls if call[0] == "generate_with_usage"]  # type: ignore[attr-defined]
    assert len(recorded) == 1
    assert recorded[0][1] == "sys-prompt"


async def test_generate_with_usage_records_exactly_one_call(
    fake_llm: Callable[..., object],
) -> None:
    """One invocation → one entry. It must NOT also record a nested "generate" call.

    `.calls` exists so graph/node tests can assert call ORDER; if the usage-aware
    variant delegated through `self.generate()` it would log a phantom second call
    and any such assertion would silently drift.
    """
    fake = fake_llm()
    await fake.generate_with_usage(  # type: ignore[attr-defined]
        system="sys", messages=[{"role": "user", "content": "hola"}]
    )
    assert [call[0] for call in fake.calls] == ["generate_with_usage"]  # type: ignore[attr-defined]


async def test_generate_with_usage_accepts_the_port_keyword_arguments(
    fake_llm: Callable[..., object],
) -> None:
    """The generator node calls it with keyword args INCLUDING max_tokens/temperature."""
    fake = fake_llm(generate_return="ok")
    result = await fake.generate_with_usage(  # type: ignore[attr-defined]
        system="sys",
        messages=[{"role": "user", "content": "hola"}],
        max_tokens=512,
        temperature=0.2,
    )
    assert result.text == "ok"
