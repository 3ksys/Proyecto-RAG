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

from collections.abc import Sequence

from mobeats_kb.application.services.access_resolution import is_permission_granted
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.domain.value_objects.scope import ConversationScope
from mobeats_kb.ports.identity_port import AccessProfile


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

        AUSENTE Y VACIO NO SE COLAPSAN, Y ES LA PARTE QUE UN ``if not`` ROMPE
        ---------------------------------------------------------------------
        Se decide con ``in``, NUNCA con la verdad del conjunto. Un area
        concedida cuya sensibilidad no clasifica ninguna coleccion tiene
        entrada ``()``: es un scope vacio LEGITIMO y MUST responder 200 con 0
        chunks (§general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error).
        Un ``if not profile.area_collection_ids.get(area)`` la trataria igual
        que un area ajena y devolveria 403 — el requirement declara los dos
        casos distintos y prohibe colapsarlos.

        Args:
            profile: el ``AccessProfile`` resuelto en la base para este request.
            scope: el scope de la consulta — un area concreta, o General.
            permission: el ``permission_key`` que la operacion exige, o ``None``
                si es solo lectura de contenido.

        Returns:
            Las colecciones que esta consulta puede leer, ordenadas y
            posiblemente vacias. Vacio significa 0 chunks, nunca "sin filtro":
            el retriever ya trata ``ANY('{}')`` como 0 filas.

        Raises:
            ForbiddenError: mismo mensaje generico que ``authorize``. MUST NOT
                filtrar el area pedida ni el nombre del permiso.
        """
        if scope.is_general:
            authorized = profile.collection_ids
        else:
            # `in` y no la verdad del conjunto: ver el parrafo "AUSENTE Y VACIO"
            # arriba. `scope.area_id` no es None aca — `ConversationScope` lo
            # garantiza en su `__post_init__`, asi que no hay un segundo
            # chequeo que pueda quedar desincronizado con el del valor.
            if scope.required_area_id not in profile.area_collection_ids:
                raise ForbiddenError("Forbidden")
            authorized = profile.area_collection_ids[scope.required_area_id]

        if permission is not None and not is_permission_granted(
            permission=permission,
            platform_permissions=profile.platform_permissions,
            admin_permissions=profile.admin_permissions,
            is_admin=profile.is_admin,
        ):
            raise ForbiddenError("Forbidden")
        return tuple(authorized)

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

    @staticmethod
    def _require_collection_in_set(*, profile: AccessProfile, collection_id: str) -> None:
        """La primera puerta, escrita UNA vez y compartida por todos los caminos.

        Escrita dos veces divergiria, y la forma de la divergencia es la peor
        posible: uno de los caminos dejaria de chequear la pertenencia y el
        sintoma seria un 200 sobre contenido ajeno, no un error.
        """
        if collection_id not in profile.collection_ids:
            raise ForbiddenError("Forbidden")
