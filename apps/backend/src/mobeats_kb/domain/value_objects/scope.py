"""``ConversationScope`` — el eje de SCOPE de consulta, separado del de autorizacion.

Solo stdlib. Sin SDKs externos, como el resto de ``domain/value_objects``.

POR QUE EXISTE UN TIPO Y NO DOS CAMPOS SUELTOS
-----------------------------------------------
``scope_kind`` y ``area_id`` solo tienen sentido juntos: la mitad de sus
combinaciones es ilegal (un area que no nombra area, un General que reclama
una). Dos campos sueltos dejan al llamante la obligacion de mantener el
invariante, y el sintoma de olvidarlo no es un error sino una fila que afirma
pertenecer a un area que nadie eligio.

GENERAL ES UN VALOR, NUNCA UNA AUSENCIA
----------------------------------------
``general-query-scope`` §el-scope-de-conversacion-es-un-valor-persistido lo
exige: el scope MUST persistirse explicitamente, MUST distinguir "area
concreta" de "General", y MUST NOT representarse General con una fila
centinela en la tabla de colecciones ni con un identificador reservado que
finja ser un area — la misma "fila mentirosa" que ADR-040 rechazo al descartar
`subareas`. Un ``area_id`` vacio o un ``project_id`` en blanco serian
exactamente esa ausencia disfrazada de valor.

LAS DOS FORMAS LEGALES SON LAS DEL CHECK DE LA BASE
----------------------------------------------------
``conversations_scope_shape`` (migracion ``b5c6d7e8f9a0``)::

    (scope_kind = 'area'    AND area_id IS NOT NULL)
 OR (scope_kind = 'general' AND area_id IS NULL)

Este tipo rechaza las MISMAS dos combinaciones ilegales, y
``test_the_legal_shapes_are_exactly_the_ones_the_database_check_allows``
compara ``LEGAL_KINDS`` contra el texto de la migracion. Dos guardas que dicen
lo mismo pueden divergir; la que alguien se olvidaria de actualizar es esta, y
entonces una forma ilegal llegaria al motor y saldria como un 500 de
constraint en vez de un rechazo del borde.

SCOPE IRRESOLUBLE Y SCOPE VACIO NO SE COLAPSAN
-----------------------------------------------
``from_wire`` LANZA ante un discriminador desconocido en vez de degradar a
General: degradar los uniria del lado permisivo, y el requirement
§la-autorizacion-de-scope-es-explicita-y-fail-closed los declara distintos —
un scope que no se puede resolver MUST rechazarse, uno que resuelve a un
conjunto vacio MUST aceptarse con 0 chunks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Final, Literal

from mobeats_kb.domain.exceptions import ValidationError

ScopeKind = Literal["area", "general"]

_AREA: Final = "area"
_GENERAL: Final = "general"


@dataclass(frozen=True, slots=True)
class ConversationScope:
    """El scope de consulta de una conversacion: un area concreta, o General.

    Construir SIEMPRE por ``general()``, ``area()`` o ``from_wire()``: el
    constructor por defecto tambien valida (``__post_init__``), pero las
    factories son las que dicen en el call site cual de las dos formas es.

    Attributes:
        kind: ``"area"`` o ``"general"``. Nunca otra cosa.
        area_id: el area, presente si y solo si ``kind == "area"``.
    """

    kind: ScopeKind
    area_id: str | None = None

    #: Los ``scope_kind`` legales, en el mismo orden que el CHECK de la base.
    LEGAL_KINDS: ClassVar[tuple[str, ...]] = (_AREA, _GENERAL)

    def __post_init__(self) -> None:
        if self.kind not in self.LEGAL_KINDS:
            raise ValidationError(
                f"scope_kind desconocido: {self.kind!r}. Los unicos legales son "
                f"{self.LEGAL_KINDS} — el mismo par que el CHECK "
                f"conversations_scope_shape acepta."
            )
        if self.kind == _AREA and not self.area_id:
            # `not self.area_id` y no `is None`: una cadena vacia se lee como
            # un scope de area que no nombra ninguna, que es peor que un None
            # porque parece poblada.
            raise ValidationError(
                f"un scope de area MUST nombrar su area; recibido area_id={self.area_id!r}."
            )
        if self.kind == _GENERAL and self.area_id is not None:
            raise ValidationError(
                f"el scope General MUST NOT reclamar un area; recibido area_id={self.area_id!r}."
            )

    @classmethod
    def general(cls) -> ConversationScope:
        """El scope General: todas las areas donde el sujeto tenga acceso."""
        return cls(kind=_GENERAL, area_id=None)

    @property
    def required_area_id(self) -> str:
        """El area de un scope de area, ya estrechada a ``str``.

        Existe para que el llamante NO repita el chequeo del invariante. Este
        modulo argumenta arriba que dos guardas que dicen lo mismo pueden
        divergir; esta property es la unica que estrecha, y su ``assert`` no
        es una guarda nueva sino la forma de decirle al verificador de tipos
        lo que ``__post_init__`` ya impone. Solo puede fallar si alguien
        construyo la instancia burlando el constructor.

        Raises:
            AssertionError: si se la pide sobre un scope General. Es un error
                de programacion del llamante, no una entrada invalida — para
                eso esta ``is_general``.
        """
        assert self.area_id is not None, "un scope de area siempre nombra un area"
        return self.area_id

    @classmethod
    def area(cls, area_id: str) -> ConversationScope:
        """El scope de UN area concreta."""
        return cls(kind=_AREA, area_id=area_id)

    @classmethod
    def from_wire(cls, *, kind: str | None, area_id: str | None) -> ConversationScope:
        """Parsear el scope tal como llega del cable o de una fila.

        ``kind=None`` NO degrada a General: un discriminador ausente es un
        scope irresoluble, y el requirement lo separa a proposito de un scope
        que resuelve vacio.

        Raises:
            ValidationError: kind desconocido o ausente, o una de las dos
                combinaciones que el CHECK de la base rechaza.
        """
        if kind is None:
            raise ValidationError(
                "el scope de consulta MUST venir declarado; no hay default "
                "seguro que elegir por el llamante."
            )
        # `kind` llega como `str` del cable; el narrowing a `ScopeKind` lo hace
        # la validacion de `__post_init__`, que es la unica fuente de verdad.
        return cls(kind=kind, area_id=area_id)  # type: ignore[arg-type]

    @property
    def is_general(self) -> bool:
        """``True`` para General. Azucar de lectura sobre ``kind``, no un tercer estado."""
        return self.kind == _GENERAL
