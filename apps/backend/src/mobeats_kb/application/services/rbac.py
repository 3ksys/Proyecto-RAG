"""RbacService — autorizacion por SUJETO y PERMISO NOMBRADO (PR2b, unidad 2b.1).

Spec: rbac-authorization §verificacion-de-membresia-al-proyecto (MODIFIED),
      §autorizacion-por-sujeto-y-permiso-nombrado (ADDED),
      §forbidden-error-bien-definido (MODIFIED).
Design: `design.md` D4 (sujeto polimorfico), D5 (el minimo de Admin no es una fila).

QUE SE RETIRO, Y POR QUE NO ES UN RENOMBRE
--------------------------------------------
Este modulo tenia una matriz literal ``_PERMISSIONS: dict[Role, frozenset[str]]``
de 6 filas (los 5 valores del enum ``Role`` + ``none``) x 4 acciones
(``READ``/``WRITE``/``DELETE``/``ADMIN``). Se retiro completa, junto con el enum
``Role`` y con el propio ``Action``.

La razon es la FORMA de esa matriz, no sus etiquetas: era una escalera monotona
(``org_admin`` contenia a ``project_manager``, que contenia a ``analyst``/``qa``,
que contenian a ``viewer``). O sea que conceder el tier alto concedia todos los
bajos por derivacion. §3 del requerimiento dice que los checkboxes de un Nivel
son "libres, sin restricciones cruzadas" y §5.2 lo repite para P/R/C, asi que
esa derivacion es exactamente lo que el modelo nuevo prohibe. Conservar
``Action`` como tier habria reintroducido por la puerta de atras la jerarquia
que `level-access-grants` acaba de rechazar.

``Action`` tampoco sobrevive como verbo. El delta lo PERMITIA ("puede sobrevivir
como nombre de la operacion") pero no lo exige, y una vez que los 13 endpoints
nombran su ``permission_key``, nadie lo lee: seria codigo muerto con un nombre
que sugiere autoridad.

LAS DOS PREGUNTAS QUE LA MATRIZ CONFLABA, AHORA SEPARADAS
-----------------------------------------------------------
- Que CONTENIDO puede leer:
    antes, ``Action.READ`` segun el tier del rol;
    ahora, la coleccion esta en ``AccessProfile.collection_ids``.
- Que CAPACIDAD puede ejercer:
    antes, ``WRITE``/``DELETE``/``ADMIN`` segun el tier;
    ahora, un ``permission_key`` nombrado.

Y el conjunto sale de la BASE por request (``AccessProfile``, resuelto en
``identity_adapter``), NUNCA de claims del token: ADR-038 fija que la
autorizacion se resuelve en Postgres. ``claims.project_ids`` y ``claims.roles``
—los dos campos que este servicio leia— desaparecen con ``role_grants`` en 2b.4.

SIGUE SIENDO PURO
-------------------
Ni I/O ni sesion: recibe el ``AccessProfile`` ya resuelto y decide. Lo garantizan
el contrato "Domain/application/ports/rag are pure" de ``lint-imports`` y
``test_permission_resolution_is_pure_without_io``. La decision
``(sujeto, permiso) -> bool`` no vive aca sino en
``application/services/access_resolution.py::is_permission_granted``, que es el
modulo que el spec designa como "modulo de resolucion" y sobre el que corre el
gate de cobertura de ramas al 100%. Este servicio es la traduccion a
``ForbiddenError``, no la regla.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from mobeats_kb.application.services.access_resolution import is_permission_granted
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.domain.value_objects.access import Sensitivity
from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
from mobeats_kb.ports.identity_port import AccessProfile
from mobeats_kb.ports.source_content_reader_port import SourceContentRef


class ScopeRevokedError(ForbiddenError):
    """A follow-up whose PERSISTED selection kept NO available part (P4).

    consulta-multi-area-coleccion, design D3: the follow-up is refused with a 403
    carrying its OWN problem ``type`` (``api/error_handlers.py``), distinct from
    the generic 403, so the client can show the clear "you no longer have access
    to any folder of this conversation" message. Nothing is retrieved, generated
    or written.

    A SUBCLASS of ``ForbiddenError`` on purpose: if its dedicated handler were
    ever missing, the generic 403 handler still catches it — the failure mode is
    a less specific message, never a 500 nor an answer.
    """


@dataclass(frozen=True, slots=True)
class EntryAvailability:
    """What ONE persisted entry contributes under the CURRENT grants (design D3, D10).

    Attributes:
        entry: the persisted entry.
        collection_ids: what it resolves to now, sorted; possibly empty.
        unavailable_folder_count: explicit folders that are no longer granted.
            Always 0 for a whole-area entry (P2: losing some folders of a whole
            area is NOT a degradation).
        area_unavailable: a whole-area entry whose area is ABSENT from the map.
            Always ``False`` for an explicit entry.
    """

    entry: ScopeEntry
    collection_ids: tuple[str, ...]
    unavailable_folder_count: int
    area_unavailable: bool

    @property
    def available(self) -> bool:
        """At least one part of the entry is still granted (possibly with 0 chunks)."""
        if self.entry.sensitivities is None:
            return not self.area_unavailable
        return self.unavailable_folder_count < len(self.entry.sensitivities)


@dataclass(frozen=True, slots=True)
class ScopeReauthorization:
    """The result of re-authorizing a persisted scope on a follow-up (design D3).

    Attributes:
        collection_ids: the ONE set the follow-up retrieves from, sorted and
            unique. Empty means 0 chunks, never "no filter".
        unavailable_folder_count: explicit folders lost since the conversation
            was created (``scope_notice.unavailable_folder_count``).
        unavailable_area_count: whole-area entries whose area has no grant left
            (``scope_notice.unavailable_area_count``).
        entries: per-entry availability, in entry order (empty for General).
    """

    collection_ids: tuple[str, ...]
    unavailable_folder_count: int = 0
    unavailable_area_count: int = 0
    entries: tuple[EntryAvailability, ...] = ()

    @property
    def is_degraded(self) -> bool:
        """``True`` iff some part is missing: the response carries ``scope_notice``."""
        return self.unavailable_folder_count > 0 or self.unavailable_area_count > 0


class RbacService:
    """Autorizar operaciones contra el sujeto resuelto del llamante.

    La llama el borde HTTP (``api/dependencies/rbac.py``) antes de cada caso de
    uso protegido. Logica pura — sin I/O, sin imports de infraestructura,
    unitariamente testeable.

    Todos los metodos comparten el MISMO mensaje generico de rechazo. Es
    deliberado: el llamante no debe poder distinguir "no ves esa carpeta" de "no
    tenes ese permiso", porque la diferencia es un oraculo sobre la
    configuracion de accesos de la organizacion. La razon exacta va a los logs.
    """

    def authorize(
        self,
        *,
        profile: AccessProfile,
        collection_id: str,
        permission: str | None = None,
    ) -> None:
        """Autorizar una operacion sobre UNA coleccion.

        Dos puertas, y su ORDEN es normativo (§verificacion-de-membresia-al-proyecto:
        *"MUST verificar, antes que cualquier otra cosa, que la coleccion
        solicitada pertenece al conjunto"*):

        1. **Pertenencia al conjunto resuelto.** Si la coleccion no esta en
           ``profile.collection_ids``, rechaza — *"sin importar que permisos
           nombrados tenga el sujeto"*. La ausencia se expresa como ausencia del
           id en el conjunto, nunca como una entrada en ``false``.
        2. **El permiso nombrado**, si la operacion exige uno.

        POR QUE EL ORDEN IMPORTA aunque las dos puertas devuelvan 403: con el
        permiso chequeado primero, un Admin con los 6 permisos pasaria la primera
        puerta sobre una coleccion que no puede ver, y lo unico que lo frenaria
        seria la segunda. Fijar el orden hace que la afirmacion del sistema sea
        "la pertenencia es previa", no "las dos casualmente rechazan".

        Un ``permission`` en ``None`` es una operacion de solo LECTURA de
        contenido (consultar, listar): el conjunto resuelto ya es la decision
        completa. No es "el tier mas bajo de la escalera" — es la ausencia de un
        eje, que es lo que distingue este modelo del viejo.

        Args:
            profile: el ``AccessProfile`` resuelto en la base para este request.
            collection_id: la coleccion que la operacion toca.
            permission: el ``permission_key`` que la operacion exige, o ``None``
                si es solo lectura de contenido.

        Raises:
            ForbiddenError: mensaje generico (``"Forbidden"``). MUST NOT filtrar
                el id de la coleccion, el numero de Nivel ni el nombre del
                permiso.
        """
        self._require_collection_in_set(profile=profile, collection_id=collection_id)
        if permission is not None and not is_permission_granted(
            permission=permission,
            platform_permissions=profile.platform_permissions,
            admin_permissions=profile.admin_permissions,
            is_admin=profile.is_admin,
        ):
            raise ForbiddenError("Forbidden")

    def authorize_admin_subject(self, *, profile: AccessProfile, collection_id: str) -> None:
        """Autorizar una operacion sobre una coleccion que exige el sujeto ADMIN.

        QUIEN LA USA: CINCO RUTAS POR DECISION DE PRODUCTO Y DOS POR HUECO
        ------------------------------------------------------------------
        **La superficie de fuentes** (admin-acceso-completo-y-shell, design D2):
        ``GET``/``POST /collections/{id}/sources``, ``POST .../sources/upload``,
        ``GET .../sources/formats`` y ``DELETE .../sources/{id}``. La bitacora
        usa ``authorize_admin_subject_many`` desde bitacora-seleccion-multiple.
        Las dos pantallas son solo del Admin por decision del usuario; subir,
        sobrescribir y borrar quedan bajo el mismo sujeto, y
        ``gestionar_fuentes_propias`` queda en el catalogo como clave reservada
        sin efecto (D7). El borrado ya estaba aca antes de ese cambio: los 5 de
        plataforma llegan a "agregar/desactivar fuentes **propias**" —
        "desactivar" no es "borrar" y "propias" no es "ajenas"— y
        ``api-endpoints §delete-source-action-delete-tier`` lo resolvio
        restringido al sujeto Admin, **no concedible a un sujeto Area+Nivel**.

        **El hueco declarado, fail-closed y reversible**: ``POST
        /documents/generate`` y ``POST /validate/test-case`` no tienen NINGUN
        permiso nombrado al que migrar, porque ninguno de los 11 del
        requerimiento los nombra.

        Se MIDIO que ninguno de los dos ultimos tiene llamador de producto: cero
        referencias a ``/documents/generate`` en ``apps/frontend/``, y de
        ``/validate/test-case`` solo quedan DEFINICIONES DE TIPO
        (``types/api.ts``), sin funcion cliente, hook ni e2e que las invoque. O
        sea que la capacidad existe a nivel de API y nadie la ejerce por el
        producto: la respuesta medida a "que pierde el usuario que hoy tiene" es
        "nada que pueda hacer desde la aplicacion".

        Se descarto inventar un 12.o ``permission_key``: el documento del cliente
        lista EXACTAMENTE 5 permisos de plataforma, asi que un sexto seria
        inventar un requerimiento. Que
        ``test_level_exposes_exactly_five_platform_permissions`` se pusiera rojo
        era el sintoma correcto, no el problema.

        **REVERSIBLE** (los dos del hueco): si el cliente los quiere abiertos a
        Miembros, es un permiso mas y un grant, no un rediseno. Abrirlo despues
        es barato; cerrarlo despues seria una fuga.

        Ser Admin NO saltea la puerta de pertenencia. El punto 1 del requirement
        prohibe explicitamente "un atajo por condicion de administrador", asi que
        un Admin sin grant sobre esa coleccion tampoco la toca.

        Raises:
            ForbiddenError: mismo mensaje generico que ``authorize``.
        """
        self._require_collection_in_set(profile=profile, collection_id=collection_id)
        if not profile.is_admin:
            raise ForbiddenError("Forbidden")

    def authorize_admin_subject_many(
        self, *, profile: AccessProfile, collection_ids: Sequence[str]
    ) -> tuple[str, ...]:
        """Autorizar una lectura sobre un CONJUNTO de colecciones con el sujeto ADMIN.

        La usa una sola ruta, ``GET /drive-sync-events`` (bitacora-seleccion-multiple,
        design D2), via ``require_admin_subject_many()``. Es la misma decision que
        ``authorize_admin_subject`` aplicada a **cada** id, y devuelve el conjunto
        autorizado para que el handler no tenga como armar otro.

        EL ORDEN DE LOS CHEQUEOS ES PARTE DEL CONTRATO
        ------------------------------------------------
        1. **Lista vacia -> 403, en una rama EXPLICITA.** ``all(...)`` sobre una
           lista vacia es ``True``: sin esta rama, la lista vacia pasaria la
           puerta de pertenencia y el listado responderia 200 sin filas, que es
           la mentira de "no hay eventos".
        2. **Sin repetidos, en el orden pedido** (``dict.fromkeys``). La
           deduplicacion vive SOLO aca: el adaptador no deduplica, y un id
           repetido que le llegara listaria dos veces cada evento.
        3. **Pertenencia de CADA id** (``_require_collection_in_set``, la misma
           primera puerta de las otras). Un id ajeno es 403, NUNCA una
           interseccion silenciosa que devuelva los eventos del resto. Un id en
           blanco no pertenece a ningun conjunto, asi que tambien es 403 aca,
           sin que nadie construya ``CollectionId("")`` (que seria un 500).
        4. **Despues, el sujeto Admin.** Mismo orden que ``authorize_admin_subject``:
           ser Admin no saltea la pertenencia.

        Raises:
            ForbiddenError: mismo mensaje generico que ``authorize``, sin
                oraculo de cual id fallo.
        """
        if not collection_ids:
            raise ForbiddenError("Forbidden")
        unique = tuple(dict.fromkeys(collection_ids))
        for collection_id in unique:
            self._require_collection_in_set(profile=profile, collection_id=collection_id)
        if not profile.is_admin:
            raise ForbiddenError("Forbidden")
        return unique

    def authorize_scope(
        self,
        *,
        profile: AccessProfile,
        scope: ConversationScope,
        permission: str | None = None,
    ) -> tuple[str, ...]:
        """Autorizar por SCOPE de consulta y devolver el conjunto autorizado.

        LA CUARTA DECISION DE AUTORIZACION, Y LA PRIMERA QUE DEVUELVE ALGO
        ------------------------------------------------------------------
        ``authorize``, ``authorize_org`` y ``authorize_admin_subject`` contestan
        si/no (``authorize_admin_subject_many``, la quinta, tambien devuelve su
        conjunto, por la misma razon). Esta contesta si/no **y con que
        conjunto**, y devolverlo no es una comodidad: es lo que impide que el
        handler arme un conjunto distinto del que se autorizo. El propio
        comentario de ``api/routers/query.py`` lo advertia antes de que esto
        existiera —derivar el scope alla desde ``profile.collection_ids``
        "seria autorizar por alcance en el handler, que es el eje que el design
        separa a proposito"—. Con la decision y el conjunto saliendo de la
        misma llamada, esa divergencia no tiene donde ocurrir.

        POR QUE NO ALCANZA ``authorize()`` (spec general-query-scope
        §la-autorizacion-de-scope-es-explicita-y-fail-closed)
        -----------------------------------------------------------
        ``authorize()`` decide sobre UNA coleccion escalar. Un scope es UN area
        (sus carpetas habilitadas) o General (todas las areas con acceso), o
        sea de 0 a N colecciones. Y ``require()`` MUST NOT relajarse para
        aceptar un scope ausente: su fail-closed incondicional y su guardrail
        se conservan intactos, y este es el hermano explicito —el mismo
        precedente que ``require_org()`` fijo para los endpoints sin coleccion
        en scope.

        LAS DOS PUERTAS, EN EL MISMO ORDEN NORMATIVO QUE ``authorize``
        --------------------------------------------------------------
        1. **Pertenencia del scope.** General SIEMPRE pasa —UC-A5 lo declara
           siempre disponible— y su conjunto puede ser vacio. Un area pasa si y
           solo si es una CLAVE de ``profile.area_collection_ids``.
        2. **El permiso nombrado**, si la operacion exige uno.

        Ser Admin NO saltea la puerta 1, igual que en
        ``authorize_admin_subject``: el requirement prohibe el atajo por
        condicion de administrador, y un Admin con todos los permisos es
        exactamente el sujeto que un atajo dejaria pasar.

        UNA SELECCION SE AUTORIZA ENTERA O SE RECHAZA ENTERA (consulta-multi-
        area-coleccion, design D3, P3)
        ---------------------------------------------------------------------
        Es la SELECCION INICIAL (la que crea la conversacion). CADA entrada
        tiene que estar autorizada; una sola que no lo este rechaza la consulta
        entera con el 403 generico, sin oraculo de cual fallo y nunca como una
        interseccion silenciosa (mismo criterio que
        ``authorize_admin_subject_many``):

        - area completa: autorizada si el area es CLAVE de
          ``profile.area_collection_ids`` (al menos una sensibilidad concedida);
        - carpetas explicitas: autorizada si CADA ``(area, sensibilidad)`` es
          clave de ``profile.folder_collection_ids``.

        La repregunta NO pasa por aca: usa ``reauthorize_persisted_scope``, que
        degrada en vez de rechazar.

        AUSENTE Y VACIO NO SE COLAPSAN, Y ES LA PARTE QUE UN ``if not`` ROMPE
        ---------------------------------------------------------------------
        Se decide con ``in``, NUNCA con la verdad del conjunto. Un area
        concedida cuya sensibilidad no clasifica ninguna coleccion tiene
        entrada ``()``: es un scope vacio LEGITIMO y MUST responder 200 con 0
        chunks (§general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error).
        Un ``if not profile.area_collection_ids.get(area)`` la trataria igual
        que un area ajena y devolveria 403 — el requirement declara los dos
        casos distintos y prohibe colapsarlos. Lo mismo vale por carpeta.

        Args:
            profile: el ``AccessProfile`` resuelto en la base para este request.
            scope: el scope de la consulta — General, o una seleccion.
            permission: el ``permission_key`` que la operacion exige, o ``None``
                si es solo lectura de contenido.

        Returns:
            Las colecciones que esta consulta puede leer, ordenadas, sin
            repetidos y posiblemente vacias. Vacio significa 0 chunks, nunca
            "sin filtro": el retriever ya trata ``ANY('{}')`` como 0 filas.

        Raises:
            ForbiddenError: mismo mensaje generico que ``authorize``. MUST NOT
                filtrar el area pedida ni el nombre del permiso.
        """
        if scope.is_general:
            authorized = profile.collection_ids
        else:
            # TODAS las entradas, sin cortar antes: `all`-semantics explicita,
            # una por una, para que ninguna posicion quede sin chequear.
            for entry in scope.entries:
                if not _entry_is_fully_granted(profile, entry):
                    raise ForbiddenError("Forbidden")
            authorized = _ordered_union(
                _entry_availability(profile, entry).collection_ids for entry in scope.entries
            )

        if permission is not None and not is_permission_granted(
            permission=permission,
            platform_permissions=profile.platform_permissions,
            admin_permissions=profile.admin_permissions,
            is_admin=profile.is_admin,
        ):
            raise ForbiddenError("Forbidden")
        return tuple(authorized)

    def reauthorize_persisted_scope(
        self, *, profile: AccessProfile, scope: ConversationScope
    ) -> ScopeReauthorization:
        """Re-authorize a conversation's PERSISTED scope on a follow-up (design D3, P4, P5).

        Runs at step 4c of ``POST /query``, AFTER ``find_own`` and BEFORE any
        retrieval or generation (the cost guard). The client's body scope is
        never an input: only the row's scope and the profile of this request.

        Rules, per part:

        - General: ``profile.collection_ids``; never degrades, never warns, and
          an empty set is still a 200 with 0 chunks.
        - Whole-area entry: available iff the area is a KEY of
          ``profile.area_collection_ids`` (absent = unavailable, ``()`` =
          available with 0 chunks — absent and empty are NOT collapsed). Losing
          some folders of a still-granted area is the dynamic P2 behaviour, not
          a degradation.
        - Explicit entry: each folder available iff ``(area, sensitivity)`` is a
          KEY of ``profile.folder_collection_ids``; a granted folder with no
          classified collection is available with 0 chunks.

        Returns:
            ``ScopeReauthorization`` with the ONE retrieval set and the counts
            for ``scope_notice`` (both 0 when nothing is missing).

        Raises:
            ScopeRevokedError: a selection with NO available part at all —
                including a selection with no entries, which must not exist but
                is refused rather than widened.
        """
        if scope.is_general:
            return ScopeReauthorization(collection_ids=tuple(profile.collection_ids))

        entries = tuple(_entry_availability(profile, entry) for entry in scope.entries)
        if not any(availability.available for availability in entries):
            raise ScopeRevokedError("Forbidden")
        return ScopeReauthorization(
            collection_ids=_ordered_union(a.collection_ids for a in entries),
            unavailable_folder_count=sum(a.unavailable_folder_count for a in entries),
            unavailable_area_count=sum(1 for a in entries if a.area_unavailable),
            entries=entries,
        )

    def entry_availability(self, *, profile: AccessProfile, entry: ScopeEntry) -> EntryAvailability:
        """The availability of ONE entry under the current grants (design D10).

        The same rules as ``reauthorize_persisted_scope``, exposed per entry so
        the conversation detail can report ``scope.entries[].available`` without
        a second copy of the rules.
        """
        return _entry_availability(profile, entry)

    def authorize_org(self, *, profile: AccessProfile, permission: str) -> None:
        """Autorizar una operacion de alcance ORGANIZACION — sin coleccion en scope.

        La usa ``require_org()`` para los endpoints que no tienen ninguna
        coleccion que resolver (``GET /users``, ``POST /users``). MUST NOT mirar
        ``profile.collection_ids``: un administrador recien creado, sin ninguna
        carpeta concedida, tiene que poder entrar a la pantalla de usuarios.
        Tener el permiso de administracion ES el hecho de membresia.

        ``is_permission_granted`` aplica la disyuncion de sujetos, asi que un
        sujeto Area+Nivel con la clave de administracion en su tupla —estado que
        la base no produce hoy, porque un Nivel no tiene filas de administracion—
        queda rechazado igual. Sin esa mitad, sembrar la fila equivocada seria
        una escalada de privilegios.

        Raises:
            ForbiddenError: mismo mensaje generico que ``authorize``.
        """
        if not is_permission_granted(
            permission=permission,
            platform_permissions=profile.platform_permissions,
            admin_permissions=profile.admin_permissions,
            is_admin=profile.is_admin,
        ):
            raise ForbiddenError("Forbidden")

    def can_read_source_content(
        self, *, authorized_collection_ids: Collection[str], source: SourceContentRef | None
    ) -> bool:
        """Decide whether the caller may read the CONTENT of a source identified by id alone.

        THE rule of ``GET /sources/{source_id}/download`` (spec rbac-authorization
        §lectura-de-contenido-de-una-fuente-por-id, design D16/D17): allowed if and
        only if the row exists, it is live (``deleted_at IS NULL``) and its
        collection is in the caller's CURRENT resolved set (``collection_ids``:
        area x sensitivity, resolved from Postgres on this request).

        PURE, and a ``bool`` rather than a ``ForbiddenError`` on purpose. Every
        denial of this route is the SAME 404 (a nonexistent id and a forbidden one
        must be indistinguishable), so raising the 403 that the other decisions of
        this service raise would be the one thing the caller must never do with it.
        The caller turns ``False`` into the single 404.

        Takes NO permission and gives the Admin NOTHING extra: reading content is the
        same capability as querying it in the chat, and an Admin whose resolved set
        lacks the collection is denied like anyone else. It does not look at the
        conversation's selected scope either: that filters retrieval by relevance and
        is not an authorization boundary (D17).
        """
        if source is None:
            return False
        if source.deleted_at is not None:
            return False
        return source.collection_id in authorized_collection_ids

    @staticmethod
    def _require_collection_in_set(*, profile: AccessProfile, collection_id: str) -> None:
        """La primera puerta, escrita UNA vez y compartida por todos los caminos.

        Escrita dos veces divergiria, y la forma de la divergencia es la peor
        posible: uno de los caminos dejaria de chequear la pertenencia y el
        sintoma seria un 200 sobre contenido ajeno, no un error.
        """
        if collection_id not in profile.collection_ids:
            raise ForbiddenError("Forbidden")


def _entry_availability(profile: AccessProfile, entry: ScopeEntry) -> EntryAvailability:
    """The single implementation of "what does this entry give me now".

    Decided with ``in`` on the maps, never with the truth of the resolved
    tuple: a granted area or folder with no classified collection maps to
    ``()`` and is AVAILABLE.
    """
    if entry.sensitivities is None:
        if entry.area_id not in profile.area_collection_ids:
            return EntryAvailability(
                entry=entry, collection_ids=(), unavailable_folder_count=0, area_unavailable=True
            )
        return EntryAvailability(
            entry=entry,
            collection_ids=tuple(sorted(profile.area_collection_ids[entry.area_id])),
            unavailable_folder_count=0,
            area_unavailable=False,
        )

    collected: list[str] = []
    missing = 0
    for sensitivity in Sensitivity:
        if sensitivity not in entry.sensitivities:
            continue
        folder = (entry.area_id, sensitivity)
        if folder in profile.folder_collection_ids:
            collected.extend(profile.folder_collection_ids[folder])
        else:
            missing += 1
    return EntryAvailability(
        entry=entry,
        collection_ids=tuple(sorted(set(collected))),
        unavailable_folder_count=missing,
        area_unavailable=False,
    )


def _entry_is_fully_granted(profile: AccessProfile, entry: ScopeEntry) -> bool:
    """The INITIAL-selection rule: every part of the entry is granted (P3)."""
    availability = _entry_availability(profile, entry)
    return not availability.area_unavailable and availability.unavailable_folder_count == 0


def _ordered_union(parts: Iterable[tuple[str, ...]]) -> tuple[str, ...]:
    """Sorted, unique union: two entries never retrieve the same collection twice."""
    return tuple(sorted({cid for part in parts for cid in part}))
