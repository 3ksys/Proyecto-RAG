"""Unit: the pure core and the renderers of the access report (spec ``access-report``).

The core takes plain rows and returns a report model; nothing here touches a
database. The oracle of every test is LITERAL — written by hand from the rows
the test builds — and never computed with ``resolve_access`` or any other
production code: a test that checks the code against itself proves nothing.
"""

from __future__ import annotations

import dataclasses
import json
import typing

import pytest

from mobeats_kb.infrastructure.ops.access_report import cli, core, loader, render
from mobeats_kb.infrastructure.ops.access_report.core import (
    AccessReport,
    AccessSnapshot,
    AreaRow,
    CollectionRow,
    GrantRow,
    LevelRow,
    UserRow,
    build_report,
)

_P, _R, _C = "publico_interno", "restringido", "confidencial"

# Two areas whose names sort opposite to their ids, so ordering by id instead of
# by name would be visible.
_A_VENTAS = "a2"
_A_ADMIN = "a1"
_L_VENTAS_1 = "l-v1"
_L_VENTAS_2 = "l-v2"
_L_ADMIN_1 = "l-a1"


def _folders(area_id: str, name: str, *, active: int = 1, indexed: int = 1) -> list[CollectionRow]:
    return [
        CollectionRow(
            id=f"{area_id}-{sens}",
            name=f"{name} / {sens}",
            area_id=area_id,
            sensitivity=sens,
            active_sources=active,
            indexed_sources=indexed,
        )
        for sens in (_P, _R, _C)
    ]


def _snapshot(
    *,
    collections: list[CollectionRow] | None = None,
    grants: list[GrantRow] | None = None,
    users: list[UserRow] | None = None,
) -> AccessSnapshot:
    return AccessSnapshot(
        areas=(AreaRow(id=_A_VENTAS, name="Ventas"), AreaRow(id=_A_ADMIN, name="Administracion")),
        collections=tuple(
            collections
            if collections is not None
            else _folders(_A_VENTAS, "Ventas") + _folders(_A_ADMIN, "Administracion")
        ),
        levels=(
            LevelRow(id=_L_VENTAS_2, area_id=_A_VENTAS, level_number=2, alias=None),
            LevelRow(id=_L_VENTAS_1, area_id=_A_VENTAS, level_number=1, alias="Junior"),
            LevelRow(id=_L_ADMIN_1, area_id=_A_ADMIN, level_number=1, alias=None),
        ),
        grants=tuple(grants or ()),
        users=tuple(users or ()),
    )


def _level(level_id: str, area_id: str, sens: str) -> GrantRow:
    return GrantRow(
        subject_kind="level", subject_level_id=level_id, area_id=area_id, sensitivity=sens
    )


def _admin(area_id: str, sens: str) -> GrantRow:
    return GrantRow(subject_kind="admin", subject_level_id=None, area_id=area_id, sensitivity=sens)


def _matrix_line(report: AccessReport, subject: str) -> core.MatrixLine:
    (line,) = [m for m in report.matrix if m.subject == subject]
    return line


def _user_line(report: AccessReport, name: str) -> core.UserLine:
    (line,) = [u for u in report.users if u.display_name == name]
    return line


def _as_dict(folders: tuple[core.AreaFolders, ...]) -> dict[str, str]:
    return {f.area: "".join(f.sensitivities) for f in folders}


# --------------------------------------------------------------------------- #
# Matrix resolution
# --------------------------------------------------------------------------- #


def test_level_subject_reaches_only_its_level_rows() -> None:
    report = build_report(
        _snapshot(
            grants=[
                _level(_L_VENTAS_1, _A_VENTAS, _P),
                _level(_L_VENTAS_2, _A_VENTAS, _R),
                _admin(_A_ADMIN, _C),
            ]
        )
    )

    assert _as_dict(_matrix_line(report, "Ventas N1").access.folders) == {"Ventas": "P"}
    assert _as_dict(_matrix_line(report, "Ventas N2").access.folders) == {"Ventas": "R"}
    assert _matrix_line(report, "Administracion N1").access.folders == ()


def test_admin_row_reaches_admin_grants_for_every_admin_user() -> None:
    report = build_report(
        _snapshot(
            grants=[
                _admin(_A_ADMIN, _C),
                _admin(_A_VENTAS, _P),
                _level(_L_VENTAS_1, _A_VENTAS, _R),
            ],
            users=[
                UserRow(display_name="Ana", status="active", is_admin=True, level_id=None),
                UserRow(display_name="Beto", status="pending", is_admin=True, level_id=None),
            ],
        )
    )

    expected = {"Administracion": "C", "Ventas": "P"}
    assert _as_dict(_matrix_line(report, "ADMIN").access.folders) == expected
    for name in ("Ana", "Beto"):
        line = _user_line(report, name)
        assert line.subject == "ADMIN"
        assert _as_dict(line.access.folders) == expected
        assert line.access.indexed_docs == 2


def test_admin_with_level_reaches_union_of_admin_and_level_rows() -> None:
    """Production (``_ACCESS_GRANTS_SQL``) ORs the two branches; so does the report."""
    report = build_report(
        _snapshot(
            grants=[_admin(_A_ADMIN, _C), _level(_L_VENTAS_1, _A_VENTAS, _R)],
            users=[
                UserRow(display_name="Ana", status="active", is_admin=True, level_id=_L_VENTAS_1)
            ],
        )
    )

    line = _user_line(report, "Ana")
    assert line.subject == "ADMIN + Ventas N1"
    assert _as_dict(line.access.folders) == {"Administracion": "C", "Ventas": "R"}


def test_user_without_level_reaches_nothing() -> None:
    report = build_report(
        _snapshot(
            grants=[_level(_L_VENTAS_1, _A_VENTAS, _P), _admin(_A_VENTAS, _P)],
            users=[UserRow(display_name="Ciro", status="active", is_admin=False, level_id=None)],
        )
    )

    line = _user_line(report, "Ciro")
    assert line.subject == "sin área/nivel"
    assert line.access.folders == ()
    assert line.access.indexed_docs == 0


def test_unclassified_collection_is_excluded_from_reach() -> None:
    collections = [
        CollectionRow(
            id="c-ok",
            name="Ok",
            area_id=_A_VENTAS,
            sensitivity=_P,
            active_sources=2,
            indexed_sources=2,
        ),
        # No sensitivity: no grant can name it.
        CollectionRow(
            id="c-nosens",
            name="Sin sens",
            area_id=_A_VENTAS,
            sensitivity=None,
            active_sources=5,
            indexed_sources=5,
        ),
        # No area: same.
        CollectionRow(
            id="c-noarea",
            name="Sin area",
            area_id=None,
            sensitivity=_P,
            active_sources=7,
            indexed_sources=7,
        ),
    ]
    report = build_report(
        _snapshot(collections=collections, grants=[_level(_L_VENTAS_1, _A_VENTAS, _P)])
    )

    assert _matrix_line(report, "Ventas N1").access.indexed_docs == 2


def test_reach_counts_only_indexed_sources() -> None:
    collections = [
        CollectionRow(
            id="c1",
            name="V P",
            area_id=_A_VENTAS,
            sensitivity=_P,
            active_sources=10,
            indexed_sources=3,
        ),
        CollectionRow(
            id="c2",
            name="V R",
            area_id=_A_VENTAS,
            sensitivity=_R,
            active_sources=4,
            indexed_sources=1,
        ),
    ]
    report = build_report(
        _snapshot(
            collections=collections,
            grants=[_level(_L_VENTAS_1, _A_VENTAS, _P), _level(_L_VENTAS_1, _A_VENTAS, _R)],
        )
    )

    assert _matrix_line(report, "Ventas N1").access.indexed_docs == 4


# --------------------------------------------------------------------------- #
# Flags
# --------------------------------------------------------------------------- #


def _kinds(report: AccessReport) -> list[str]:
    return [f.kind for f in report.flags]


def test_flag_unclassified_collection() -> None:
    collections = _folders(_A_VENTAS, "Ventas") + [
        CollectionRow(
            id="c-x",
            name="Huerfana",
            area_id=None,
            sensitivity=None,
            active_sources=0,
            indexed_sources=0,
        )
    ]
    report = build_report(_snapshot(collections=collections))

    flags = [f for f in report.flags if f.kind == "sin_clasificar"]
    assert len(flags) == 1
    assert "Huerfana" in flags[0].message
    assert "nadie la ve" in flags[0].message


def test_flag_sensitivity_jump_without_public() -> None:
    report = build_report(
        _snapshot(
            grants=[
                # Jump: R without P in Ventas.
                _level(_L_VENTAS_1, _A_VENTAS, _R),
                # No jump: P and C in Administracion.
                _level(_L_VENTAS_1, _A_ADMIN, _P),
                _level(_L_VENTAS_1, _A_ADMIN, _C),
                # Jump: C without P for ADMIN in Administracion.
                _admin(_A_ADMIN, _C),
            ]
        )
    )

    jumps = sorted(f.message for f in report.flags if f.kind == "salto_de_sensibilidad")
    assert len(jumps) == 2
    assert any("Ventas N1" in m and "Ventas" in m and "R" in m for m in jumps)
    assert any("ADMIN" in m and "Administracion" in m for m in jumps)
    assert not any("Ventas N1" in m and "Administracion" in m for m in jumps)


def test_flag_user_without_area_level() -> None:
    report = build_report(
        _snapshot(
            users=[
                UserRow(display_name="Ciro", status="active", is_admin=False, level_id=None),
                # An admin without level is NOT flagged: admin rows give it access.
                UserRow(display_name="Ana", status="active", is_admin=True, level_id=None),
            ]
        )
    )

    flags = [f for f in report.flags if f.kind == "sin_area_nivel"]
    assert len(flags) == 1
    assert "Ciro" in flags[0].message


def test_flag_sources_not_yet_indexed() -> None:
    collections = [
        CollectionRow(
            id="c1",
            name="Pendiente",
            area_id=_A_VENTAS,
            sensitivity=_P,
            active_sources=5,
            indexed_sources=3,
        ),
        CollectionRow(
            id="c2",
            name="Al dia",
            area_id=_A_VENTAS,
            sensitivity=_R,
            active_sources=2,
            indexed_sources=2,
        ),
    ]
    report = build_report(_snapshot(collections=collections))

    flags = [f for f in report.flags if f.kind == "fuentes_sin_indexar"]
    assert len(flags) == 1
    assert "Pendiente" in flags[0].message
    assert "2 de 5" in flags[0].message


def test_no_flags_on_a_clean_scene() -> None:
    report = build_report(
        _snapshot(
            grants=[_level(_L_VENTAS_1, _A_VENTAS, _P), _level(_L_VENTAS_1, _A_VENTAS, _R)],
            users=[
                UserRow(display_name="Ana", status="active", is_admin=False, level_id=_L_VENTAS_1)
            ],
        )
    )

    assert report.flags == ()


# --------------------------------------------------------------------------- #
# Ordering and model shape
# --------------------------------------------------------------------------- #


def test_report_ordering_is_deterministic() -> None:
    snapshot = _snapshot(
        grants=[_level(_L_VENTAS_1, _A_VENTAS, _C), _level(_L_VENTAS_1, _A_ADMIN, _P)],
        users=[
            UserRow(display_name="Zoe", status="active", is_admin=False, level_id=_L_VENTAS_1),
            UserRow(display_name="Ana", status="active", is_admin=False, level_id=None),
            UserRow(display_name="Mia", status="active", is_admin=True, level_id=None),
        ],
    )
    reversed_snapshot = dataclasses.replace(
        snapshot,
        areas=tuple(reversed(snapshot.areas)),
        collections=tuple(reversed(snapshot.collections)),
        levels=tuple(reversed(snapshot.levels)),
        grants=tuple(reversed(snapshot.grants)),
        users=tuple(reversed(snapshot.users)),
    )

    report = build_report(snapshot)
    assert build_report(reversed_snapshot) == report

    # Areas by NAME (not id), levels by number, ADMIN last.
    assert [m.subject for m in report.matrix] == [
        "Administracion N1",
        "Ventas N1",
        "Ventas N2",
        "ADMIN",
    ]
    # Admins first, then by name.
    assert [u.display_name for u in report.users] == ["Mia", "Ana", "Zoe"]
    # Folders by area name, sensitivities in P, R, C order.
    assert _matrix_line(report, "Ventas N1").access.folders == (
        core.AreaFolders(area="Administracion", sensitivities=("P",)),
        core.AreaFolders(area="Ventas", sensitivities=("C",)),
    )
    assert [(c.area, c.sensitivity) for c in report.collections][:3] == [
        ("Administracion", "P"),
        ("Administracion", "R"),
        ("Administracion", "C"),
    ]


def _field_names(cls: type, seen: set[type] | None = None) -> set[str]:
    seen = seen if seen is not None else set()
    if cls in seen or not dataclasses.is_dataclass(cls):
        return set()
    seen.add(cls)
    names: set[str] = set()
    hints = typing.get_type_hints(cls)
    for field in dataclasses.fields(cls):
        names.add(field.name)
        for arg in _flatten(hints[field.name]):
            names |= _field_names(arg, seen)
    return names


def _flatten(tp: object) -> list[type]:
    out: list[type] = [tp] if isinstance(tp, type) else []
    for arg in typing.get_args(tp):
        out.extend(_flatten(arg))
    return out


def test_report_model_has_no_email_field() -> None:
    names = _field_names(AccessReport) | _field_names(AccessSnapshot)
    # Non-vacuity: the walk reached the nested user rows and lines.
    assert {"display_name", "status", "indexed_docs", "sensitivities"} <= names
    assert not [n for n in names if "mail" in n.lower()]


def test_users_query_does_not_select_email() -> None:
    sql = str(loader.USERS_SQL).lower()
    assert "display_name" in sql  # non-vacuity: it IS the users query
    assert "mail" not in sql


# --------------------------------------------------------------------------- #
# Renderers
# --------------------------------------------------------------------------- #


def _compact_scene() -> AccessSnapshot:
    return _snapshot(
        grants=[
            # Ventas N1: P everywhere, plus R in Ventas.
            _level(_L_VENTAS_1, _A_VENTAS, _P),
            _level(_L_VENTAS_1, _A_VENTAS, _R),
            _level(_L_VENTAS_1, _A_ADMIN, _P),
            # Ventas N2: P only in Ventas, so no compaction.
            _level(_L_VENTAS_2, _A_VENTAS, _P),
            _level(_L_VENTAS_2, _A_ADMIN, _R),
        ]
    )


def test_text_compacts_public_in_every_area() -> None:
    report = build_report(_compact_scene())

    folders = render.format_folders(_matrix_line(report, "Ventas N1").access, report.area_names)

    assert folders == "P en todas las áreas + Ventas:PR"


def test_text_compacts_to_public_only_when_nothing_else() -> None:
    report = build_report(
        _snapshot(grants=[_level(_L_VENTAS_1, _A_VENTAS, _P), _level(_L_VENTAS_1, _A_ADMIN, _P)])
    )

    folders = render.format_folders(_matrix_line(report, "Ventas N1").access, report.area_names)

    assert folders == "P en todas las áreas"


def test_text_lists_every_area_when_public_is_missing_somewhere() -> None:
    report = build_report(_compact_scene())

    folders = render.format_folders(_matrix_line(report, "Ventas N2").access, report.area_names)

    assert folders == "Administracion:R; Ventas:P"


def test_text_output_has_all_sections_in_spanish() -> None:
    report = build_report(
        _snapshot(
            grants=[_level(_L_VENTAS_1, _A_VENTAS, _R)],
            users=[UserRow(display_name="Ciro", status="active", is_admin=False, level_id=None)],
        )
    )

    text = render.render_text(report)

    for heading in ("1. Colecciones", "2. Matriz configurada", "3. Usuarios", "Observaciones"):
        assert heading in text
    assert "Ventas N1 (Junior)" in text
    assert "sin área/nivel" in text
    assert "salto de sensibilidad" in text


def test_json_output_carries_all_sections() -> None:
    report = build_report(
        _snapshot(
            grants=[_admin(_A_VENTAS, _P)],
            users=[UserRow(display_name="Ana", status="active", is_admin=True, level_id=None)],
        )
    )

    payload = json.loads(render.render_json(report))

    assert set(payload) == {"org_id", "collections", "matrix", "users", "flags"}
    (admin,) = [m for m in payload["matrix"] if m["subject"] == "ADMIN"]
    assert admin["access"]["folders"] == [{"area": "Ventas", "sensitivities": ["P"]}]
    assert payload["users"][0]["display_name"] == "Ana"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def test_cli_rejects_invalid_org_id(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.build_parser().parse_args(["--org-id", "not-a-uuid"])

    assert excinfo.value.code == 2
    assert "UUID" in capsys.readouterr().err


def test_cli_requires_org_id() -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.build_parser().parse_args([])

    assert excinfo.value.code == 2


def test_cli_format_defaults_to_text_and_accepts_json() -> None:
    org = "455de1e7-eca1-41a6-8467-9086e1dae138"
    assert cli.build_parser().parse_args(["--org-id", org]).format == "text"
    assert cli.build_parser().parse_args(["--org-id", org, "--format", "json"]).format == "json"
