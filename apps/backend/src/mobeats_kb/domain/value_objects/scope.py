"""``ConversationScope`` — el eje de SCOPE de consulta, separado del de autorizacion.

Solo stdlib (mas el enum ``Sensitivity`` del propio dominio). Sin SDKs externos,
como el resto de ``domain/value_objects``.

DOS FORMAS: GENERAL, O UNA SELECCION DE ENTRADAS POR AREA (design D1)
---------------------------------------------------------------------
``consulta-multi-area-coleccion`` reemplaza la forma ``area`` (UN area concreta)
por ``selection``: una lista no vacia de ``ScopeEntry``, cada una un area con
uno de dos tipos:

- **area completa** (``sensitivities is None``) — DINAMICA (P2): en cada
  pregunta resuelve a las carpetas que el Nivel habilita en ese momento;
- **carpetas explicitas** (``sensitivities`` = subconjunto no vacio de
  ``Sensitivity``) — ESTATICA (P8).

Un area legacy es ``selection([A:toda])`` sin perdida, asi que no hay dos formas
de decir lo mismo (la opcion (b) del D1, descartada).

GENERAL ES UN VALOR, NUNCA UNA AUSENCIA
----------------------------------------
``general-query-scope`` §el-scope-de-conversacion-es-un-valor-persistido: General
MUST NOT representarse con una fila centinela, un identificador reservado ni
una seleccion que enumere todas las areas. Por eso una seleccion VACIA es una
forma ilegal y no "General por otro nombre".

LAS FORMAS ILEGALES SE RECHAZAN, NUNCA SE FUSIONAN
---------------------------------------------------
Todas lanzan ``ValidationError``, que el borde (``require_scope()``) traduce a
403: un scope irresoluble es una decision de autorizacion negativa
(``query-scope-selection`` §el-alcance-es-general-o-una-seleccion-de-entradas-por-area).

- ``scope_kind`` fuera de ``LEGAL_KINDS`` (incluido el ``"area"`` anterior);
- General con entradas; seleccion sin entradas o con mas de ``MAX_SCOPE_ENTRIES``;
- la misma area en dos entradas (``A`` completa mas ``A {C}`` es ambiguo:
  fusionar elegiria un significado que el llamante no declaro);
- una entrada con ``sensitivities`` vacio o con un valor fuera del enum.

Una sensibilidad REPETIDA dentro de una entrada se deduplica (es un conjunto),
no se rechaza. El orden de las entradas se conserva: es la ``position``
persistida y la "primera" de la etiqueta P7.

``LEGAL_KINDS`` TIENE QUE COINCIDIR CON EL CHECK DE LA BASE
-----------------------------------------------------------
``test_the_legal_shapes_are_exactly_the_ones_the_database_check_allows`` compara
``LEGAL_KINDS`` contra el ``scope_kind IN (...)`` de la migracion que introduce
``selection``. Dos guardas que dicen lo mismo pueden divergir; la que alguien se
olvidaria de actualizar es esta.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import ClassVar, Final, Literal

from mobeats_kb.domain.exceptions import ValidationError
from mobeats_kb.domain.value_objects.access import Sensitivity

ScopeKind = Literal["general", "selection"]

_GENERAL: Final = "general"
_SELECTION: Final = "selection"

#: Tope de entradas de una seleccion (design D2). Vive SOLO en el dominio: la
#: dependencia parsea antes que la validacion del body, asi que un
#: ``max_length`` en el modelo Pydantic seria una rama 422 inalcanzable.
MAX_SCOPE_ENTRIES: Final = 100


@dataclass(frozen=True, slots=True)
class ScopeEntry:
    """Una entrada de una seleccion: un area, completa o con carpetas explicitas.

    Attributes:
        area_id: el area. Nunca vacia.
        sensitivities: ``None`` = el area completa, dinamica (P2). Un conjunto no
            vacio = esas carpetas, estaticas (P8). Se normaliza a
            ``frozenset[Sensitivity]`` en el constructor, asi que un valor fuera
            del enum es una forma ilegal y no una carpeta mas.
    """

    area_id: str
    sensitivities: frozenset[Sensitivity] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.area_id, str) or not self.area_id:
            # `not self.area_id` y no `is None`: una cadena vacia es una entrada
            # que no nombra ningun area, peor que un None porque parece poblada.
            raise ValidationError(
                f"una entrada de scope MUST nombrar su area; recibido {self.area_id!r}."
            )
        if self.sensitivities is None:
            return
        try:
            normalized = frozenset(Sensitivity(value) for value in self.sensitivities)
        except (ValueError, TypeError) as exc:
            raise ValidationError(
                "una entrada de carpetas explicitas solo admite "
                f"{tuple(member.value for member in Sensitivity)}."
            ) from exc
        if not normalized:
            raise ValidationError(
                "una entrada de carpetas explicitas MUST nombrar al menos una; "
                "para el area completa, sensitivities es null."
            )
        object.__setattr__(self, "sensitivities", normalized)

    @property
    def is_whole_area(self) -> bool:
        """``True`` para el area completa (dinamica); ``False`` para carpetas explicitas."""
        return self.sensitivities is None

    @property
    def sensitivity_values(self) -> tuple[str, ...] | None:
        """Las carpetas explicitas como literales del DDL, en el ORDEN DEL ENUM.

        ``None`` para el area completa. Ordenadas por el enum y no por el
        conjunto: un orden que depende del hash convierte una asercion de
        igualdad —o un ``text[]`` persistido— en una loteria.
        """
        if self.sensitivities is None:
            return None
        return tuple(member.value for member in Sensitivity if member in self.sensitivities)


@dataclass(frozen=True, slots=True)
class ConversationScope:
    """El scope de consulta de una conversacion: General, o una seleccion.

    Construir por ``general()``, ``selection()`` o ``from_wire()``. El
    constructor por defecto tambien valida (``__post_init__``).

    Attributes:
        kind: ``"general"`` o ``"selection"``. Nunca otra cosa.
        entries: vacio si y solo si ``kind == "general"``; de 1 a
            ``MAX_SCOPE_ENTRIES`` entradas, cada area una sola vez, en el orden
            enviado, para una seleccion.
    """

    kind: ScopeKind
    entries: tuple[ScopeEntry, ...] = ()

    #: Los ``scope_kind`` legales, los mismos que el CHECK de la base.
    LEGAL_KINDS: ClassVar[tuple[str, ...]] = (_GENERAL, _SELECTION)

    def __post_init__(self) -> None:
        if self.kind not in self.LEGAL_KINDS:
            raise ValidationError(
                f"scope_kind desconocido: {self.kind!r}. Los unicos legales son {self.LEGAL_KINDS}."
            )
        if self.kind == _GENERAL:
            if self.entries:
                raise ValidationError("el scope General MUST NOT llevar entradas.")
            return
        if not self.entries:
            raise ValidationError(
                "una seleccion MUST llevar al menos una entrada; para todas las "
                "areas, el scope es General."
            )
        if len(self.entries) > MAX_SCOPE_ENTRIES:
            raise ValidationError(
                f"una seleccion admite como maximo {MAX_SCOPE_ENTRIES} entradas; "
                f"recibidas {len(self.entries)}."
            )
        area_ids = [entry.area_id for entry in self.entries]
        if len(set(area_ids)) != len(area_ids):
            raise ValidationError(
                "la misma area MUST NOT aparecer en dos entradas: se rechaza, no se fusiona."
            )

    @classmethod
    def general(cls) -> ConversationScope:
        """El scope General: todo lo que el Nivel habilita en cada pregunta."""
        return cls(kind=_GENERAL)

    @classmethod
    def selection(cls, entries: Iterable[ScopeEntry]) -> ConversationScope:
        """Una seleccion de entradas por area, en el orden dado."""
        return cls(kind=_SELECTION, entries=tuple(entries))

    @classmethod
    def from_wire(cls, *, kind: object, entries: object) -> ConversationScope:
        """Parsear el scope tal como llega del cable (body de ``POST /query``).

        ``kind=None`` NO degrada a General: la ausencia del discriminador la
        resuelve la dependencia, que sabe si el body declaro un scope o no.
        Toda forma mal tipada (``entries`` que no es lista, una entrada que no
        es objeto, un ``area_id`` que no es texto) es ``ValidationError`` y
        NUNCA ``TypeError``: lo segundo saldria como un 500.

        Raises:
            ValidationError: cualquier forma ilegal (ver el docstring del modulo).
        """
        if not isinstance(kind, str) or kind not in cls.LEGAL_KINDS:
            raise ValidationError(
                f"scope_kind desconocido o ausente: {kind!r}. Los unicos legales son "
                f"{cls.LEGAL_KINDS}."
            )
        if entries is None:
            raw_entries: list[object] = []
        elif isinstance(entries, list):
            raw_entries = entries
        else:
            raise ValidationError("entries MUST ser una lista de entradas por area.")
        if kind == _GENERAL:
            if raw_entries:
                raise ValidationError("el scope General MUST NOT llevar entradas.")
            return cls.general()
        return cls.selection(_entry_from_wire(raw) for raw in raw_entries)

    @property
    def is_general(self) -> bool:
        """``True`` para General. Azucar de lectura sobre ``kind``, no un tercer estado."""
        return self.kind == _GENERAL

    @property
    def area_ids(self) -> tuple[str, ...]:
        """Las areas de las entradas, en orden. Vacio para General."""
        return tuple(entry.area_id for entry in self.entries)


def _entry_from_wire(raw: object) -> ScopeEntry:
    """Una entrada del cable: ``{"area_id": str, "sensitivities": list[str] | null}``."""
    if not isinstance(raw, Mapping):
        raise ValidationError("cada entrada de una seleccion MUST ser un objeto.")
    area_id = raw.get("area_id")
    if not isinstance(area_id, str):
        raise ValidationError("cada entrada de una seleccion MUST nombrar su area_id.")
    sensitivities = raw.get("sensitivities")
    if sensitivities is None:
        return ScopeEntry(area_id=area_id, sensitivities=None)
    if not isinstance(sensitivities, list) or not all(
        isinstance(value, str) for value in sensitivities
    ):
        raise ValidationError("sensitivities MUST ser null o una lista de literales.")
    # `frozenset(str)` y no de `Sensitivity`: la conversion —y su rechazo de un
    # literal desconocido— la hace UNA sola vez `ScopeEntry.__post_init__`.
    return ScopeEntry(area_id=area_id, sensitivities=frozenset(sensitivities))
