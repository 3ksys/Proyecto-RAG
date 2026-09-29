"""Pydantic schemas for ``GET /areas`` — el catalogo ASIGNABLE (PR3b, unidad 1).

Spec: api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas

POR QUE HACE FALTA UN ENDPOINT Y NO ALCANZA CON DERIVAR EL CATALOGO DE
``GET /users``
----------------------------------------------------------------------
Es una trampa de arranque con la firma de funcionar, y las dos derivaciones se
ven iguales:

- Las opciones de **filtro** de la pantalla de gestion SI se pueden derivar de
  las filas ya cargadas: solo se puede filtrar lo que se cargo.
- Las opciones **asignables** NO. Derivadas de la lista, la PRIMERA persona de
  un Area no seria creable nunca —ningun usuario cargado la nombra— y un Area
  recien creada seria invisible.

TRES MODELOS ANIDADOS Y NO SEIS CAMPOS PLANOS
----------------------------------------------
Los tres selectores de la pantalla —Area, Nivel, Sub-area— estan ENCADENADOS:
el Nivel elegible depende del Area, y la Sub-area tambien. Una lista plana de
niveles con su ``area_id`` obligaria a cada cliente a reagrupar, y dos clientes
reagrupando divergen. La forma anidada hace que la pertenencia sea del PAYLOAD
y no de la disciplina del consumidor — la misma razon por la que
``UserSubjectOut`` es un objeto y no seis campos sueltos.

LO QUE ESTE PAYLOAD **NO** LLEVA, Y POR QUE
--------------------------------------------
- **Ninguna coleccion ni sensibilidad.** El Area tiene 3 carpetas fijas
  (``collections_area_sensitivity_uq``), pero eso es el eje de ACCESO A
  CONTENIDO y lo resuelve ``level_area_access``. Este endpoint responde una
  sola pregunta: que Areas, Niveles y Sub-areas se pueden ASIGNAR como sujeto.
  Mezclar las dos cosas convertiria un catalogo de identidad en una vista de
  permisos, que es la pantalla 2b.6 (UC-R2) y tiene su propio requirement.
- **Ningun conteo de usuarios.** Nada en los tres selectores lo lee, y un campo
  que nadie lee es dato muerto que igual hay que mantener coherente.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from mobeats_kb.api.schemas.problem import ProblemDetail


class AreaLevelOut(BaseModel):
    """Un Nivel de un Area — la unidad que el sujeto de un Miembro referencia.

    ``level_number`` es la IDENTIDAD estable del Nivel (§3) y ``alias`` es
    opcional y SIN efecto funcional: nada lo lee para decidir acceso. Viajan
    los dos porque la UI muestra el alias cuando existe y el numero cuando no,
    y decidir eso en el servidor obligaria a mandar una etiqueta ya compuesta
    que el cliente no podria volver a separar.

    ``id`` viaja porque es lo que el cuerpo de ``POST /users`` y
    ``PATCH /users/{id}`` persiste (``users.level_id``). Sin el, el cliente
    tendria que adivinarlo del numero, y **derivar un id de un numero es
    exactamente lo que este endpoint existe para evitar**: los Niveles son
    fijos —3 por Area, creados con el Area— asi que sintetizar los tres desde el
    numero PARECE seguro y produce un id inexistente que el alta rechaza con
    422 ``unknown area or level``.
    """

    id: str
    level_number: int
    alias: str | None = None


class AreaSubareaOut(BaseModel):
    """Una Sub-area — informativa y no filtrante (§1, UC-A3).

    Solo ``id`` y ``name``: no condiciona ningun acceso, asi que no hay ningun
    otro atributo suyo que un selector necesite.
    """

    id: str
    name: str


class AreaOut(BaseModel):
    """Un Area con sus Niveles y sus Sub-areas.

    ``levels`` y ``subareas`` son listas que pueden venir VACIAS, y ninguna de
    las dos es un caso teorico:

    - ``subareas: []`` es el estado NORMAL de todo despliegue hoy — la tabla
      nace vacia y no tiene ningun escritor (el CRUD es trabajo de PR6, su
      permiso ``crear_editar_subareas`` ya existe en el catalogo).
    - ``levels: []`` describe un Area creada sin sus Niveles. El modelo los
      declara fijos, pero el payload devuelve **los que hay**, no tres
      sintetizados: ver el docstring de ``AreaLevelOut``.
    """

    id: str
    name: str
    levels: list[AreaLevelOut]
    subareas: list[AreaSubareaOut]
    folders_linked_count: int = 0


class ListAreasResponse(BaseModel):
    """Envuelto en un objeto y no un array desnudo, igual que
    ``ListUsersResponse``: deja agregar un campo hermano (un cursor, un total)
    sin romper a todos los clientes.
    """

    areas: list[AreaOut]


# ---------------------------------------------------------------------------
# PR6-A-BE — superficie de escritura (api-endpoints §post-areas-...,
# §patch-areas-..., §delete-areas-..., §subareas-crud-...,
# §put-carpetas-vincula-o-cambia-el-link-de-drive)
# ---------------------------------------------------------------------------


class CreateAreaRequest(BaseModel):
    """``POST /areas`` acepta UNICAMENTE el nombre (UC-A1)."""

    name: str


class AreaFolderOut(BaseModel):
    """Una de las 3 carpetas fijas (``collections`` con ``sensitivity`` no nula).

    ``drive_link`` viaja ``None`` cuando la carpeta nace sin vincular —estado
    valido, nunca de error (`areas-folders-levels`
    §carpeta-sin-vincular-no-es-estado-de-error).
    """

    id: str
    sensitivity: str
    drive_link: str | None = None


class CreateAreaResponse(BaseModel):
    """``POST /areas`` responde el Area con sus 3 carpetas y sus 3 Niveles,
    tal como el escenario del requirement lo pide — sin un segundo request.
    """

    id: str
    name: str
    folders: list[AreaFolderOut]
    levels: list[AreaLevelOut]


class PatchAreaRequest(BaseModel):
    """``PATCH /areas/{id}`` acepta UNICAMENTE el nombre — el unico campo mutable
    del Area (UC-A1, §6.5.2: sin control de edicion mas amplio en el Figma).
    """

    name: str


class PatchAreaResponse(BaseModel):
    id: str
    name: str


class PatchLevelAliasRequest(BaseModel):
    """``PATCH /areas/{area_id}/levels/{level_number}`` acepta UNICAMENTE el
    alias (areas-folders-levels §nivel-con-nombre-fijo-y-alias-editable).

    ``model_config = ConfigDict(extra="forbid")``: el NUMERO es la identidad
    estable del Nivel y el NOMBRE se deriva de ese numero — ninguno de los dos
    es editable, y `extra="forbid"` convierte mandar `name` (o cualquier otra
    clave) en un 422 ANTES de que el handler corra, mismo criterio que
    `AdminPermissionsRequest` usa para el minimo de Admin. Sin `extra="forbid"`
    (el default de Pydantic v2 es `ignore`), un cliente podria mandar `name` y
    la API lo ignoraria en silencio en vez de rechazarlo — que es exactamente
    lo que el escenario "el nombre del nivel no es editable" pide que NO pase.
    """

    model_config = ConfigDict(extra="forbid")

    alias: str | None = None


class PatchLevelAliasResponse(BaseModel):
    id: str
    level_number: int
    alias: str | None = None


class CreateSubareaRequest(BaseModel):
    """``POST /areas/{area_id}/subareas`` — alta bajo un Area (UC-A3)."""

    name: str


class SubareaWriteOut(BaseModel):
    """Forma comun de respuesta de alta/edicion de Sub-area."""

    id: str
    area_id: str
    name: str


class PatchSubareaRequest(BaseModel):
    """``PATCH /subareas/{id}`` acepta UNICAMENTE el nombre (UC-A3: alta y
    edicion de nombre, ninguna otra cosa).
    """

    name: str


class PutFolderLinkRequest(BaseModel):
    """``PUT /areas/{area_id}/folders/{sensitivity}/link``.

    MUST NOT validar accesibilidad de Drive — declarado fuera de alcance
    (`areas-folders-levels`, encabezado: "la integracion real con Google
    Drive... esta fuera de alcance").
    """

    drive_link: str


class PutFolderLinkResponse(BaseModel):
    id: str
    area_id: str
    sensitivity: str
    drive_link: str


class DriveFolderAlreadyLinkedProblem(ProblemDetail):
    """409 de ``PUT .../link`` cuando la carpeta de Drive ya esta vinculada a otra
    carpeta de la organizacion (vincular-carpeta-mensaje-de-duplicado).

    ``linked_area_name`` y ``linked_sensitivity`` son MIEMBROS DE EXTENSION de
    RFC 7807 §3.2, igual que los de ``DuplicateSourceNameProblem``: ``ProblemDetail``
    solo trae ``code``, que es un conjunto cerrado y no puede llevar un nombre.
    Nombran DONDE ya esta vinculada; el frontend arma el texto con ellos y con el
    ``type``, nunca con el ``detail``.

    SIN FUGA NUEVA: la ruta exige ``require_org(vincular_carpetas_drive)``, un
    permiso de administracion de la organizacion, y ese mismo llamante ya ve
    TODAS las Areas y sus carpetas por ``GET /areas`` y ``GET /areas/{area_id}``.
    Cuando la busqueda posterior al rollback no encuentra la otra carpeta (una
    carrera), los dos miembros van AUSENTES, no en null.
    """

    type: str = "https://mobeats.io/problems/drive-folder-already-linked"
    linked_area_name: str | None = None
    linked_sensitivity: str | None = None


# ---------------------------------------------------------------------------
# A-FE.7 — GET /areas/{area_id} (api-endpoints §get-detalle-de-area)
# ---------------------------------------------------------------------------


class AreaDetailFolderOut(BaseModel):
    """Una de las 3 carpetas fijas, con su estado REAL de vinculacion.

    A diferencia de `AreaFolderOut` (la forma de `POST /areas`, donde
    ``drive_link`` es lo unico que hace falta), este endpoint agrega
    ``linked`` -- el booleano que `get-areas-catalogo-asignable-...` excluye
    a proposito del catalogo y difiere a "el endpoint de detalle de Area".

    ``drive_link`` MUST ser ``string | null`` y NUNCA opcional: opcional
    volveria indistinguible "no esta vinculada" de "el servidor no mando el
    campo" (mismo argumento que `project_id` en la proyeccion de
    conversaciones).
    """

    id: str
    sensitivity: str
    drive_link: str | None = None
    linked: bool


class AreaDetailResponse(BaseModel):
    """``GET /areas/{area_id}`` -- el detalle que el catalogo NO lleva.

    Las 3 carpetas MUST venir siempre las 3, incluso sin vincular
    (`areas-folders-levels`: una carpeta sin vincular no es estado de error).
    """

    id: str
    name: str
    folders: list[AreaDetailFolderOut]
    subareas: list[AreaSubareaOut]
