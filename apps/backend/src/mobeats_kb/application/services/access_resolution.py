"""Resolver unico de accesos del MVP1 — funcion pura, sin I/O.

Spec: level-access-grants §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
Spec: identity-provisioning §resolucion-de-permisos-a-tres-niveles-mas-especifico-gana
      (MODIFIED: las concesiones se UNEN, nunca compiten)
Design: `design.md` D4, y el diagrama "una funcion, dos consumidores".

REEMPLAZA A ``permission_resolution.py``, NO LO SIMPLIFICA
-----------------------------------------------------------
El resolver viejo expandia a ``{collection_id: role}`` con most-specific-wins.
Esa regla no se puede traducir: presuponia un ORDEN entre alcances para decidir
cual gana, y en el modelo nuevo no hay ningun orden que decidir. ``P``, ``R`` y
``C`` son booleanos INDEPENDIENTES —el JSON de la matriz lo declara con
``semantics.hierarchical: false`` y 25 de sus 85 accesos otorgan ``R``/``C``
sin ``P``— asi que dos concesiones sobre la misma area no compiten: se unen.
Revocar es BORRAR la fila, nunca agregar una fila que gane.

Mientras dure PR2a los dos modulos conviven: ``role_grants`` sigue siendo la
autoridad de los 13 endpoints hasta PR2b, que es cuando
``permission_resolution.py`` se borra.

UNA FUNCION, DOS CONSUMIDORES
-------------------------------
``resolve_access`` alimenta el payload de ``/me`` **y** el conjunto de
``collection_id`` que filtra el retrieval. Es la garantia estructural contra el
riesgo R1: no hay forma de que ``/me`` muestre una sensibilidad que el filtro
SQL no aplique, porque no hay dos fuentes que puedan divergir.

PURA DE VERDAD, Y VERIFICADA
------------------------------
Nada de I/O: el adapter lee las filas de Postgres y las entrega como datos
planos. Lo garantizan dos gates distintos — el contrato "Domain/application/
ports/rag are pure" de ``lint-imports`` y ``test_permission_resolution_is_pure_without_io``,
que mira el AST de ESTE archivo y falla dentro de la suite dirigida, que es
donde alguien esta trabajando cuando introduce el import.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    MINIMUM_ADMIN_PERMISSION_KEY,
    PLATFORM_PERMISSION_KEYS,
    Sensitivity,
)


@dataclass(frozen=True, slots=True)
class AreaSensitivityGrant:
    """Una fila de ``level_area_access`` YA filtrada por sujeto.

    El filtro por sujeto (``subject_level_id = :level`` o ``subject_kind =
    'admin'``) lo hace el SQL, no esta funcion: es un predicado indexado y
    traerlo a Python obligaria a leer la matriz entera de la organizacion para
    descartar casi todo. Lo que queda aca es lo que NO se puede delegar al
    motor sin repetirlo: la union sin jerarquia.
    """

    area_id: str
    sensitivity: Sensitivity


@dataclass(frozen=True, slots=True)
class ClassifiedCollection:
    """Una fila de ``collections`` CON sensibilidad asignada.

    Las colecciones sin clasificar (``sensitivity IS NULL``) no llegan hasta
    aca: son inalcanzables por construccion, porque ningun grant puede nombrar
    una sensibilidad que la coleccion no tiene. Es fail-closed y es deliberado
    — una coleccion sin clasificar no cae en ninguna carpeta, asi que nadie la
    ve hasta que un Admin la clasifica.
    """

    collection_id: str
    area_id: str
    sensitivity: Sensitivity


@dataclass(frozen=True, slots=True)
class ResolvedAccess:
    """Lo que el sujeto puede ver, en las TRES formas que los consumidores usan.

    ``area_sensitivities`` es lo que viaja en ``/me``: solo areas con al menos
    una sensibilidad, porque la ausencia es dispersa tambien en el cable.
    ``collection_ids`` es lo que filtra el retrieval en modo General.
    ``area_collection_ids`` es lo que lo filtra cuando la consulta nombra UN
    area. Las tres salen del MISMO recorrido, asi que no pueden discrepar.

    POR QUE EL MAPA POR AREA VIVE ACA Y NO EN EL CONSUMIDOR (PR3c, unidad 3.5)
    ---------------------------------------------------------------------------
    La tupla plana alcanza para General —es su union exacta— y NO alcanza para
    una consulta a un area concreta: el consumidor tendria que decidir cuales
    de esos ids pertenecen al area, y para eso volveria a leer ``collections``.
    Esa segunda lectura seria una SEGUNDA fuente de la misma verdad, o sea
    exactamente la divergencia que el docstring del modulo ("una funcion, dos
    consumidores") existe para impedir: ``/me`` podria mostrar una
    sensibilidad que el filtro SQL no aplica.

    ``collection_ids`` se DERIVA del mapa —no se calcula en paralelo— asi que
    la igualdad "union del mapa == tupla plana" no es una convencion que un
    test verifica a posteriori, es una consecuencia de como se construye.

    UNA ENTRADA VACIA Y UNA CLAVE AUSENTE SIGNIFICAN COSAS DISTINTAS
    ----------------------------------------------------------------
    Ausente = el sujeto no tiene NINGUNA sensibilidad concedida en esa area, y
    el consumidor MUST responder 403. Presente con ``()`` = tiene una
    concesion pero ninguna coleccion clasificada cae dentro, y entonces MUST
    responder 200 con 0 chunks (``general-query-scope``
    §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error). Colapsar las
    dos convertiria un scope vacio legitimo en un rechazo, o al reves.

    ``folder_collection_ids`` ES LA FORMA MAS FINA, Y LAS OTRAS DOS SE DERIVAN DE
    ELLA (consulta-multi-area-coleccion, design D4)
    ---------------------------------------------------------------------------
    Una entrada de carpetas explicitas (``[A:{C}]``) necesita saber que coleccion
    es la carpeta ``(A, C)``. Una clave por carpeta CONCEDIDA; presente con
    ``()`` si ninguna coleccion clasificada cae ahi. ``area_collection_ids`` es
    la union por area de este mapa y ``collection_ids`` la union total, asi que
    las tres no pueden discrepar: no se calculan en paralelo.
    """

    area_sensitivities: Mapping[str, frozenset[Sensitivity]]
    collection_ids: tuple[str, ...]
    area_collection_ids: Mapping[str, tuple[str, ...]]
    folder_collection_ids: Mapping[tuple[str, Sensitivity], tuple[str, ...]]


def resolve_access(
    *,
    grants: Iterable[AreaSensitivityGrant],
    collections: Iterable[ClassifiedCollection],
    area_id: str | None = None,
) -> ResolvedAccess:
    """Unir las concesiones del sujeto y expandirlas a colecciones concretas.

    Args:
        grants: las filas de ``level_area_access`` del sujeto. Vacio significa
            "sin acceso", nunca "sin restriccion".
        collections: las colecciones CLASIFICADAS de la organizacion.
        area_id: scope de consulta. ``None`` es el modo General (todas las
            areas con acceso); un valor concreto restringe a esa area. Nunca
            AMPLIA: el resultado filtrado es siempre un subconjunto del sin
            filtrar, porque el filtro se aplica DESPUES de resolver y no
            agrega nada.

    Returns:
        ``ResolvedAccess`` con el mapa por area y la tupla de ids, ordenada
        para que dos llamadas con la misma entrada devuelvan la misma salida
        (un conjunto no ordenado convertiria un test de igualdad en una
        loteria y un plan de consulta en algo no reproducible).
    """
    granted: dict[str, set[Sensitivity]] = {}
    for grant in grants:
        if area_id is not None and grant.area_id != area_id:
            continue
        # UNION, no comparacion. Ningun `if es_mas_especifico` aca: no existe
        # un orden entre sensibilidades que permita decir cual gana, y
        # escribir uno equivaldria a rellenar hacia abajo.
        granted.setdefault(grant.area_id, set()).add(grant.sensitivity)

    # UN SOLO RECORRIDO DE ``collections``, Y NO ES UN DETALLE DE ESTILO:
    # ``collections`` es un ``Iterable``, asi que un generador agotado en la
    # primera pasada devolveria vacio en la segunda — el mapa o la tupla plana
    # quedarian vacios sin ninguna excepcion que lo dijera.
    #
    # Las carpetas del mapa son las de ``granted``, no las de ``collections``:
    # una carpeta sin concesion MUST estar AUSENTE (ver el docstring de
    # ``ResolvedAccess``), y una concedida sin coleccion clasificada MUST estar
    # presente con ``()``. Lo mismo vale, un nivel arriba, para las areas.
    per_folder: dict[tuple[str, Sensitivity], list[str]] = {
        (area, sensitivity): [] for area, senses in granted.items() for sensitivity in senses
    }
    for collection in collections:
        folder = (collection.area_id, collection.sensitivity)
        if folder in per_folder:
            per_folder[folder].append(collection.collection_id)

    folder_collection_ids = {folder: tuple(sorted(ids)) for folder, ids in per_folder.items()}

    # DERIVADA del mapa por carpeta (design D4): las areas con concesion son
    # exactamente las que tienen al menos una carpeta concedida, asi que un area
    # concedida conserva su clave aunque todas sus carpetas esten vacias.
    per_area: dict[str, list[str]] = {area: [] for area in granted}
    for (area, _sensitivity), ids in folder_collection_ids.items():
        per_area[area].extend(ids)
    area_collection_ids = {area: tuple(sorted(ids)) for area, ids in per_area.items()}

    # DERIVADA del mapa, no calculada en paralelo: asi la union del mapa y esta
    # tupla no PUEDEN discrepar, en vez de coincidir por convencion.
    collection_ids = tuple(sorted(cid for ids in area_collection_ids.values() for cid in ids))

    return ResolvedAccess(
        area_sensitivities={area: frozenset(senses) for area, senses in granted.items()},
        collection_ids=collection_ids,
        area_collection_ids=area_collection_ids,
        folder_collection_ids=folder_collection_ids,
    )


def resolve_platform_permissions(*, granted_keys: Iterable[str]) -> tuple[str, ...]:
    """Los ``permission_key`` de plataforma vigentes del sujeto.

    Filtra contra el catalogo: una fila con una clave desconocida —tipeada a
    mano, o sobreviviente de un permiso retirado— se IGNORA en vez de viajar al
    frontend, donde nadie sabria que hacer con ella. El orden es el del
    catalogo, no el de la base, para que el payload sea estable.

    NO recibe ``is_admin`` a proposito: el rol Admin tiene su propio conjunto
    (``resolve_admin_permissions``), y §6.4 declara que mezclar los dos ejes es
    la escalada de privilegios que este modelo evita. Un parametro que la
    funcion ignora es una invitacion a que alguien lo lea manana.
    """
    granted = set(granted_keys)
    return tuple(key for key in PLATFORM_PERMISSION_KEYS if key in granted)


def resolve_admin_permissions(*, granted_keys: Iterable[str], is_admin: bool) -> tuple[str, ...]:
    """Los permisos de administracion vigentes. El minimo va SIEMPRE (design D5).

    El minimo —el acceso a la pantalla de configuracion de roles y permisos— es
    una CONSTANTE del resolver y no una fila destildable. Razon: el invariante
    del modelo es "ausencia de fila = sin acceso", y una fila que puede existir
    puede faltar; si falta justo esa, el Admin se queda sin ningun camino de
    vuelta desde la UI.

    LA SEGUNDA DEFENSA TODAVIA NO EXISTE, Y ESTE DOCSTRING LO DECIA AL REVES
    ————————————————————————————————————-
    Aca decia: "La API ademas rechaza con 400 cualquier intento de quitarlo,
    pero esa es la segunda defensa, no la primera". Es FALSO: no hay ningun
    endpoint que escriba permisos de administracion —el router de la pantalla
    de configuracion (UC-R2b) no existe todavia— asi que no hay nada que pueda
    rechazar un payload que nadie puede mandar.

    Corregido en PR2b (unidad 2b.6). Una afirmacion de defensa inexistente es
    PEOR que la ausencia de la defensa: quien lea esto asume dos capas, y la
    unica que hay es esta constante. El 4R marco exactamente esta linea.

    Cuando el endpoint exista, MUST rechazar con 400 todo payload que intente
    quitar `MINIMUM_ADMIN_PERMISSION_KEY`, y este parrafo se reescribe
    afirmandolo —con su test, `test_minimum_admin_permission_cannot_be_disabled_via_api`.
    Hasta entonces la defensa que SI existe es esta: la constante se agrega al
    conjunto ANTES de filtrar, asi que no hay estado de la base que pueda
    producir un Admin sin ella.

    Un NO-admin devuelve la tupla vacia aunque tenga filas sembradas: sin esta
    mitad, la constante del minimo seria una escalada de privilegios.
    """
    if not is_admin:
        return ()
    granted = set(granted_keys) | {MINIMUM_ADMIN_PERMISSION_KEY}
    return tuple(key for key in ADMIN_PERMISSION_KEYS if key in granted)


def is_permission_granted(
    *,
    permission: str,
    platform_permissions: Iterable[str],
    admin_permissions: Iterable[str],
    is_admin: bool,
) -> bool:
    """La decision de autorizacion: ``(sujeto, permiso nombrado) -> bool``.

    Spec: rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado.
    REEMPLAZA a ``RbacService._PERMISSIONS``, la matriz `rol x accion` indexada
    por el enum ``Role``.

    LO QUE CAMBIA NO ES LA TABLA, ES SU FORMA
    -------------------------------------------
    La matriz vieja era una ESCALERA MONOTONA: ``org_admin`` contenia a
    ``project_manager``, que contenia a ``analyst``/``qa``, que contenian a
    ``viewer``. O sea que conceder el tier alto concedia todos los bajos por
    derivacion. §3 del requerimiento dice que los checkboxes de un Nivel son
    "libres, sin restricciones cruzadas", asi que esa derivacion es exactamente
    lo que el modelo nuevo prohibe: 11 booleanos independientes, sin orden.

    Cuatro propiedades, en el orden en que el codigo las aplica:

    1. **Sujetos disjuntos.** Un permiso de administracion solo lo puede tener
       el sujeto Admin; uno de plataforma, solo un sujeto Area+Nivel. Cruzarlos
       se rechaza (§6.4: dar "configurar roles y permisos de cualquier area" a un
       Nivel es una escalada de privilegios). El chequeo va contra ``is_admin``,
       NO contra "que la clave este en la tupla": hoy un Admin tiene
       ``level_id NULL`` y por lo tanto ninguna fila en
       ``platform_permission_grants``, asi que sin esta mitad la propiedad se
       cumpliria por un accidente de los datos y se romperia en silencio el dia
       que un Admin tenga Nivel.
    2. **Dispersa y fail-closed.** Fila ausente = denegado. No hay default
       permisivo ni atajo por condicion de administrador.
    3. **Sin jerarquia.** Ningun permiso implica otro; no hay comparacion entre
       claves en ningun lado de esta funcion.
    4. **Pura.** Sin I/O: recibe las tuplas ya resueltas.

    Una clave que no pertenece a ninguno de los dos catalogos cae al ``False``
    final. Es deliberado y es la direccion segura: un ``permission_key`` mal
    tipeado en un endpoint lo deja CERRADO, no abierto. Abierto seria un
    endpoint sin autorizacion que ningun test de ruta detecta, porque la ruta
    responde 200.

    Args:
        permission: el ``permission_key`` que la operacion exige.
        platform_permissions: los 5 de plataforma vigentes del sujeto
            (``AccessProfile.platform_permissions``).
        admin_permissions: los de administracion vigentes
            (``AccessProfile.admin_permissions``), que ya incluyen el minimo no
            destildable cuando el sujeto es Admin.
        is_admin: si el sujeto es el rol Admin.

    Returns:
        ``True`` solo si el permiso pertenece al catalogo del sujeto Y esta
        concedido para el.
    """
    if permission in ADMIN_PERMISSION_KEYS:
        return is_admin and permission in set(admin_permissions)
    if permission in PLATFORM_PERMISSION_KEYS:
        return not is_admin and permission in set(platform_permissions)
    return False
