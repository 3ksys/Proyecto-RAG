# Delta for frontend-e2e

> Nota heredada de la "Declaración de estado de la suite E2E (2026-09-08)" de este spec: ningún job
> de CI invoca Playwright hoy, así que ningún escenario de abajo tiene evidencia ejecutada. Este
> delta no cambia ese estado — solo actualiza la ruta citada.
>
> `Claims.project_ids` (mock-oidc-strategy) es el claim de IdP vestigial protegido por decisión —
> NO se toca. `roles: { "proj-1": "..." }` en los fixtures de `auth.loginAs` describe literalmente
> lo que el helper sigue inyectando (muerto por inferencia, no por nombre) — tampoco se toca en
> este cambio.

## MODIFIED Requirements

### Requirement: rbac-viewer-no-ve-control-alta-source

Un usuario sin el permiso nombrado de alta de fuentes MUST NOT ver el control de alta de source. El
ocultamiento MUST implementarse con `useCan(permission: PermissionKey)`. Si el usuario entra
directamente a `/sources`, MUST ver la página con el formulario oculto/deshabilitado, sin redirect.
El backend sigue siendo la autoridad: `POST /collections/{id}/sources` responde 403.
(Previously: "el backend sigue siendo la autoridad: `POST /projects/{id}/sources` responde 403".)

(Los tres escenarios de este requirement —botón oculto, página accesible sin form, y "preguntar no
exige permiso nombrado"— no citan la ruta de colección en su GIVEN/WHEN/THEN y no cambian.)
