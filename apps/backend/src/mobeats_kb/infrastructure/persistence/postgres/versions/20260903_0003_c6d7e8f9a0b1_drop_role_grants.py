"""areas-niveles-proyectos-mvp1 — PR2b, unidad 2b.4: dropear `role_grants`.

Spec: rls-multitenancy §REMOVED role-grants-alcance-polimorfico-org-area-collection-con-rls
Design: `design.md:223-224` ("PR2b dropea `role_grants`, el enum `Role`,
        `permission_resolution.py` y ...").
Decision 4 de `tasks.md`: los 2 tests CRITICAL cross-tenant se reapuntaron a
`level_area_access` en la unidad 2b.2, ANTES de este drop. El orden no es
estilistico: al revés, los dos quedarian rojos contra una tabla inexistente
entre dos commits, y un CRITICAL rojo por diseño transitorio es indistinguible
de uno roto de verdad.

POR QUE LA TABLA MUERE EN VEZ DE PERDER UNA COLUMNA
-----------------------------------------------------
El spec dejaba abiertas dos ramas: `role_grants` sobrevive sin la columna `role`
como vinculo de alcance, o el acceso de contenido se muda ENTERO a la tabla
dispersa. Gano la segunda, y no por gusto: lo que `role_grants` expresaba era
`(usuario, alcance) -> rol`, o sea un TIER por alcance. El modelo nuevo no tiene
tiers y su sujeto no es una persona sino un NIVEL, asi que no queda ninguna
columna con significado — ni `user_id`, que es el eje que el modelo nuevo
justamente no usa para el acceso de contenido.

La unidad 2b.1 ya dejo la tabla SIN NINGUN LECTOR de produccion: los 13
endpoints autorizan contra `AccessProfile`, `GET /users` devuelve el sujeto,
`POST /users` escribe columnas de `users`, `/me` retiro `project_ids`/`roles`, y
el R11 de compartir resuelve con `resolve_access`. Este drop no cambia
comportamiento: retira estructura que ya no se consulta.

DESTRUCTIVO Y DECLARADO
------------------------
Bajar y volver a subir NO restaura los grants: `downgrade()` recrea la TABLA con
su forma final exacta pero vacia. Es la unica opcion honesta — los datos que
vivian ahi no tienen representacion en el modelo nuevo (un tier no se deriva de
una sensibilidad), asi que no hay nada que copiar de vuelta. Se recrea la forma
igual, y no un `NotImplementedError`, para que `alembic downgrade` siga siendo
una operacion valida en la cadena: una migracion que rompe el downgrade rompe
tambien el de todas las que vengan despues.

`openspec/config.yaml:73` exige avisar antes de un merge destructivo; el aviso
es este docstring mas la fila del `apply-progress`.
"""

from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c6d7e8f9a0b1"
down_revision: str = "b5c6d7e8f9a0"
branch_labels: None = None
depends_on: None = None


def upgrade() -> None:
    # La politica cae implicitamente con el DROP TABLE; se nombra igual para que
    # un lector no tenga que saberlo (mismo criterio que la migracion MVP1).
    op.execute("DROP POLICY IF EXISTS tenant_isolation_role_grants ON role_grants")
    # Sin CASCADE A PROPOSITO. Si algo todavia dependiera de esta tabla —una
    # vista, una FK— el DROP tiene que FALLAR y decirlo, no arrastrarlo en
    # silencio. Verificado antes de escribir esto: ninguna otra tabla la
    # referencia (`role_grants` es la que apunta a `users`/`collections`/`areas`,
    # nunca al reves).
    op.execute("DROP TABLE IF EXISTS role_grants")


def downgrade() -> None:
    # La forma FINAL de la tabla, o sea el acumulado de las cuatro migraciones
    # que la construyeron: `c0d1e2f3a4b5` (creacion), `d1e2f3a4b5c6` (el tercer
    # alcance `area`), `f3a4b5c6d7e8` (`granted_via`) y `a4b5c6d7e8f9` (el
    # rename de `projects` a `collections`, que cambio el TARGET de la FK).
    #
    # Escrita de una sola vez y no como cuatro pasos: reproducir la historia
    # paso por paso invitaria a que alguien la lea como "asi quedo despues de
    # cada una", y lo unico que importa es que el estado final sea el mismo que
    # el `upgrade` borro.
    op.execute(
        """
        CREATE TABLE role_grants (
            id            uuid PRIMARY KEY,
            org_id        uuid NOT NULL REFERENCES orgs(id),
            user_id       uuid NOT NULL,
            scope_type    text NOT NULL,
            collection_id uuid NULL,
            area_id       uuid NULL,
            role          text NOT NULL CHECK (role IN
                            ('org_admin', 'project_manager', 'analyst', 'qa', 'viewer')),
            granted_at    timestamptz NOT NULL DEFAULT now(),
            granted_by    uuid NULL,
            granted_via   text NOT NULL DEFAULT 'admin'
                            CHECK (granted_via IN ('admin', 'self_service')),
            FOREIGN KEY (user_id, org_id)       REFERENCES users(id, org_id),
            FOREIGN KEY (collection_id, org_id) REFERENCES collections(id, org_id),
            FOREIGN KEY (area_id, org_id)       REFERENCES areas(id, org_id),
            FOREIGN KEY (granted_by, org_id)    REFERENCES users(id, org_id),
            CONSTRAINT role_grants_scope_type_check
                CHECK (scope_type IN ('org', 'area', 'collection')),
            CONSTRAINT role_grants_scope_shape CHECK (
                (scope_type = 'org'        AND area_id IS NULL     AND collection_id IS NULL)
             OR (scope_type = 'area'       AND area_id IS NOT NULL AND collection_id IS NULL)
             OR (scope_type = 'collection' AND area_id IS NULL     AND collection_id IS NOT NULL)
            )
        )
        """
    )
    # Los TRES indices unicos parciales, no un UNIQUE tolerante a NULL: en un
    # UNIQUE ordinario los NULL son distintos entre si, asi que la fila de
    # alcance `org` (las otras dos columnas en NULL) se podria duplicar sin que
    # nada la frene. Misma razon que `level_area_access_*_uq`.
    op.execute(
        "CREATE UNIQUE INDEX role_grants_org_uq ON role_grants (user_id) WHERE scope_type = 'org'"
    )
    op.execute(
        "CREATE UNIQUE INDEX role_grants_collection_uq "
        "ON role_grants (user_id, collection_id) WHERE collection_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX role_grants_area_uq "
        "ON role_grants (user_id, area_id) WHERE area_id IS NOT NULL"
    )
    op.execute("ALTER TABLE role_grants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE role_grants FORCE  ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation_role_grants ON role_grants
            FOR ALL
            USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON role_grants TO mobeats_app")
