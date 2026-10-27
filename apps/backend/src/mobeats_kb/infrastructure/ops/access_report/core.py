"""Pure core of the access report: plain rows in, a report model out. No I/O.

THE RESOLUTION IS PRODUCTION'S, NOT A COPY OF IT
------------------------------------------------
"Who reaches what" is decided by ``resolve_access`` — the SAME function
``PostgresIdentityAdapter._access_profile`` calls for ``/me`` and for retrieval —
fed with the same two inputs production feeds it:

- the subject's grants, filtered like ``_ACCESS_GRANTS_SQL``: the rows of its
  Level (``subject_level_id``) OR, for an admin, the ``subject_kind = 'admin'``
  rows. An admin WITH a Level gets the union of both, exactly like the SQL ``OR``;
- the CLASSIFIED collections, filtered like ``_CLASSIFIED_COLLECTIONS_SQL``: only
  collections with a sensitivity AND an area can be reached.

The only thing this module adds is the counting: a reachable document is a
source that is not deleted AND has finished indexing (``status = 'completed'``) —
what retrieval can actually return.

NO PII BEYOND THE DISPLAY NAME
------------------------------
No row and no line of this module has an email field, and the loader does not
select the column. ``test_report_model_has_no_email_field`` walks the model.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from mobeats_kb.application.services.access_resolution import (
    AreaSensitivityGrant,
    ClassifiedCollection,
    resolve_access,
)
from mobeats_kb.domain.value_objects.access import SENSITIVITY_BY_MATRIX_CODE, Sensitivity

#: ``publico_interno`` -> ``P``; the abbreviation is the client's vocabulary.
CODE_BY_SENSITIVITY: dict[str, str] = {
    sensitivity.value: code for code, sensitivity in SENSITIVITY_BY_MATRIX_CODE.items()
}
_CODE_ORDER = ("P", "R", "C")

ADMIN_SUBJECT = "ADMIN"
NO_SUBJECT = "sin área/nivel"


# --------------------------------------------------------------------------- #
# Input rows (what the loader reads)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True)
class AreaRow:
    id: str
    name: str


@dataclass(frozen=True, slots=True)
class CollectionRow:
    """A collection with its source counts. ``area_id``/``sensitivity`` may be NULL."""

    id: str
    name: str
    area_id: str | None
    sensitivity: str | None
    active_sources: int
    indexed_sources: int


@dataclass(frozen=True, slots=True)
class LevelRow:
    id: str
    area_id: str
    level_number: int
    alias: str | None


@dataclass(frozen=True, slots=True)
class GrantRow:
    """One ``level_area_access`` row, UNFILTERED by subject."""

    subject_kind: str
    subject_level_id: str | None
    area_id: str
    sensitivity: str


@dataclass(frozen=True, slots=True)
class UserRow:
    display_name: str
    status: str
    is_admin: bool
    level_id: str | None


@dataclass(frozen=True, slots=True)
class AccessSnapshot:
    """Everything the report reads, for ONE organization."""

    areas: tuple[AreaRow, ...]
    collections: tuple[CollectionRow, ...]
    levels: tuple[LevelRow, ...]
    grants: tuple[GrantRow, ...]
    users: tuple[UserRow, ...]
    org_id: str = ""


# --------------------------------------------------------------------------- #
# Output model (what the renderers print)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True)
class AreaFolders:
    """The enabled folders of ONE area, as codes in ``P, R, C`` order."""

    area: str
    sensitivities: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SubjectAccess:
    folders: tuple[AreaFolders, ...]
    indexed_docs: int


@dataclass(frozen=True, slots=True)
class CollectionLine:
    name: str
    area: str | None
    sensitivity: str | None
    active_sources: int
    indexed_sources: int


@dataclass(frozen=True, slots=True)
class MatrixLine:
    subject: str
    alias: str | None
    access: SubjectAccess


@dataclass(frozen=True, slots=True)
class UserLine:
    display_name: str
    status: str
    subject: str
    access: SubjectAccess


@dataclass(frozen=True, slots=True)
class Flag:
    """An OBJECTIVE observation; the report never judges what the client wants."""

    kind: str
    message: str


@dataclass(frozen=True, slots=True)
class AccessReport:
    org_id: str
    area_names: tuple[str, ...]
    collections: tuple[CollectionLine, ...]
    matrix: tuple[MatrixLine, ...]
    users: tuple[UserLine, ...]
    flags: tuple[Flag, ...]


# --------------------------------------------------------------------------- #
# Build
# --------------------------------------------------------------------------- #


def _code(sensitivity: str | None) -> str | None:
    if sensitivity is None:
        return None
    return CODE_BY_SENSITIVITY.get(sensitivity, sensitivity)


def _code_rank(code: str | None) -> int:
    return _CODE_ORDER.index(code) if code in _CODE_ORDER else len(_CODE_ORDER)


class _Resolver:
    def __init__(self, snapshot: AccessSnapshot) -> None:
        self.area_name = {a.id: a.name for a in snapshot.areas}
        self._indexed = {c.id: c.indexed_sources for c in snapshot.collections}
        # Same predicate as `_CLASSIFIED_COLLECTIONS_SQL`.
        self._classified = tuple(
            ClassifiedCollection(
                collection_id=c.id, area_id=c.area_id, sensitivity=Sensitivity(c.sensitivity)
            )
            for c in snapshot.collections
            if c.sensitivity is not None and c.area_id is not None
        )
        self._grants = snapshot.grants

    def grants_for(self, *, level_id: str | None, is_admin: bool) -> tuple[GrantRow, ...]:
        """Same predicate as ``_ACCESS_GRANTS_SQL``: level rows OR admin rows."""
        return tuple(
            g
            for g in self._grants
            if (level_id is not None and g.subject_level_id == level_id)
            or (is_admin and g.subject_kind == "admin")
        )

    def access(self, grants: Iterable[GrantRow]) -> SubjectAccess:
        resolved = resolve_access(
            grants=tuple(
                AreaSensitivityGrant(area_id=g.area_id, sensitivity=Sensitivity(g.sensitivity))
                for g in grants
            ),
            collections=self._classified,
        )
        folders = tuple(
            sorted(
                (
                    AreaFolders(
                        area=self.area_name.get(area_id, area_id),
                        sensitivities=tuple(
                            sorted((_code(s.value) or "" for s in senses), key=_code_rank)
                        ),
                    )
                    for area_id, senses in resolved.area_sensitivities.items()
                ),
                key=lambda f: f.area,
            )
        )
        docs = sum(self._indexed.get(cid, 0) for cid in resolved.collection_ids)
        return SubjectAccess(folders=folders, indexed_docs=docs)


def _level_label(level: LevelRow, area_name: dict[str, str]) -> str:
    return f"{area_name.get(level.area_id, level.area_id)} N{level.level_number}"


def _jump_flags(subject: str, access: SubjectAccess) -> list[Flag]:
    return [
        Flag(
            kind="salto_de_sensibilidad",
            message=(
                f"{subject}: en {f.area} tiene {''.join(f.sensitivities)} sin P "
                "(salto de sensibilidad)"
            ),
        )
        for f in access.folders
        if "P" not in f.sensitivities
    ]


def _collection_flags(lines: Sequence[CollectionLine]) -> list[Flag]:
    flags: list[Flag] = []
    for line in lines:
        where = (
            f"«{line.name}» ({line.area or 'sin área'} {line.sensitivity or 'sin sensibilidad'})"
        )
        if line.area is None or line.sensitivity is None:
            flags.append(
                Flag(kind="sin_clasificar", message=f"{where}: sin clasificar: nadie la ve")
            )
        pending = line.active_sources - line.indexed_sources
        if pending > 0:
            flags.append(
                Flag(
                    kind="fuentes_sin_indexar",
                    message=f"{where}: {pending} de {line.active_sources} fuentes sin indexar",
                )
            )
    return flags


def build_report(snapshot: AccessSnapshot) -> AccessReport:
    """Turn one organization's rows into the report. Deterministic for any input order."""
    resolver = _Resolver(snapshot)
    area_name = resolver.area_name

    collections = tuple(
        sorted(
            (
                CollectionLine(
                    name=c.name,
                    area=area_name.get(c.area_id) if c.area_id is not None else None,
                    sensitivity=_code(c.sensitivity),
                    active_sources=c.active_sources,
                    indexed_sources=c.indexed_sources,
                )
                for c in snapshot.collections
            ),
            key=lambda c: (
                c.area is None,
                c.area or "",
                _code_rank(c.sensitivity),
                c.name,
                c.active_sources,
                c.indexed_sources,
            ),
        )
    )

    levels = sorted(
        snapshot.levels,
        key=lambda lv: (area_name.get(lv.area_id, lv.area_id), lv.level_number, lv.id),
    )
    level_by_id = {lv.id: lv for lv in snapshot.levels}
    matrix = [
        MatrixLine(
            subject=_level_label(lv, area_name),
            alias=lv.alias,
            access=resolver.access(resolver.grants_for(level_id=lv.id, is_admin=False)),
        )
        for lv in levels
    ]
    matrix.append(
        MatrixLine(
            subject=ADMIN_SUBJECT,
            alias=None,
            access=resolver.access(resolver.grants_for(level_id=None, is_admin=True)),
        )
    )

    users: list[tuple[bool, UserLine]] = []
    for u in snapshot.users:
        level = level_by_id.get(u.level_id) if u.level_id is not None else None
        level_label = _level_label(level, area_name) if level is not None else None
        if u.is_admin:
            subject = f"{ADMIN_SUBJECT} + {level_label}" if level_label else ADMIN_SUBJECT
        else:
            subject = level_label or NO_SUBJECT
        line = UserLine(
            display_name=u.display_name,
            status=u.status,
            subject=subject,
            access=resolver.access(resolver.grants_for(level_id=u.level_id, is_admin=u.is_admin)),
        )
        users.append((u.is_admin, line))
    # Admins first, then by name; status and subject only break ties.
    users.sort(
        key=lambda pair: (not pair[0], pair[1].display_name, pair[1].status, pair[1].subject)
    )
    user_lines = tuple(line for _is_admin, line in users)

    flags = _collection_flags(collections)
    for matrix_line in matrix:
        flags.extend(_jump_flags(matrix_line.subject, matrix_line.access))
    flags.extend(
        Flag(
            kind="sin_area_nivel",
            message=f"Usuario «{u.display_name}» ({u.status}): sin área/nivel",
        )
        for u in user_lines
        if u.subject == NO_SUBJECT
    )

    return AccessReport(
        org_id=snapshot.org_id,
        area_names=tuple(sorted(area_name.values())),
        collections=collections,
        matrix=tuple(matrix),
        users=user_lines,
        flags=tuple(flags),
    )
