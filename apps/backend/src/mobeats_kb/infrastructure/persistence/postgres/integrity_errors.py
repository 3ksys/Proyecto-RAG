"""Read an ``IntegrityError`` by SQLSTATE and constraint NAME, never by message.

Moved out of ``api/routers/areas.py`` (lote-chico-rutas-y-errores) when a second
router needed the same reading: ``roles_permissions.py`` maps a foreign-key
violation of a vanished Area or Level to 404, and ``areas.py`` maps its own.
Two private copies of the cause-chain walk would drift, and the first version of
that walk already cost a 500 (see ``violated_constraint``).

By the NAME and not by the text of the message: the name is an identifier this
repo controls and a migration renames in plain sight; the message is Postgres
prose, translatable and versioned.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError

#: SQLSTATE of a foreign-key violation.
FOREIGN_KEY_VIOLATION = "23503"
#: SQLSTATE of a unique violation.
UNIQUE_VIOLATION = "23505"


def violated_constraint(exc: IntegrityError) -> str | None:
    """The name of the violated constraint, or None.

    THE CAUSE CHAIN IS WALKED, and it is not decorative: SQLAlchemy wraps the
    asyncpg error in its own DBAPI ``IntegrityError``, so ``exc.orig`` is NOT the
    ``UniqueViolationError`` and has no ``constraint_name`` -- the datum lives
    one level below. Reading it straight from ``exc.orig`` returns None every
    time and the branch that consults it goes silently dead (measured: the first
    version of the ``PUT .../link`` fix answered 500).
    """
    cause: BaseException | None = exc.orig
    while cause is not None:
        name = getattr(cause, "constraint_name", None)
        if name:
            return str(name)
        cause = cause.__cause__
    return None


def sqlstate(exc: IntegrityError) -> str | None:
    """The SQLSTATE of the error, walking the cause chain.

    Same reason as ``violated_constraint``: the datum lives on the asyncpg error
    (``sqlstate``) or on SQLAlchemy's adapter (``pgcode``), one level below
    ``exc.orig`` depending on the version, so the whole chain is searched
    instead of guessing where it is.
    """
    cause: BaseException | None = exc.orig
    while cause is not None:
        for attribute in ("sqlstate", "pgcode"):
            value = getattr(cause, attribute, None)
            if value:
                return str(value)
        cause = cause.__cause__
    return None


def is_foreign_key_violation_of(exc: IntegrityError, constraints: frozenset[str]) -> bool:
    """True only for a 23503 whose constraint is one of ``constraints``.

    Both conditions, never one: a bare ``except IntegrityError`` -- or a check
    on the SQLSTATE alone -- turns any unforeseen integrity defect of the same
    statement into the business answer, which is how a legitimate 500 gets
    disguised as a 404 or a 409.
    """
    return sqlstate(exc) == FOREIGN_KEY_VIOLATION and violated_constraint(exc) in constraints
