# docs/interactives

Vistas **HTML interactivas** de la documentación — autocontenidas (CSS + JS inline, sin dependencias externas). Se abren directo en el browser (doble click o `Open with…`).

> **Fuente de verdad:** el Markdown en `docs/` (versionado, revisable en MR, renderiza en GitLab). Estos HTML son **snapshots interactivos** de esa documentación. Si cambia la arquitectura o los costos, actualizá el `.md` correspondiente y regenerá el HTML.

| Archivo | Documento fuente | Descripción |
|---------|------------------|-------------|
| [`aws-architecture-dev.html`](./aws-architecture-dev.html) | [`../architecture/aws-architecture-dev.md`](../architecture/aws-architecture-dev.md) | Arquitectura AWS del entorno dev (B8): servicios clickeables con detalle funcional + desglose de costos reales. ⚠️ **VENCIDO** — ver abajo |

> ⚠️ **`aws-architecture-dev.html` está desactualizado (auditoría del 2026-09-02).** Muestra
> **Cognito** como IdP y la Lambda Pre-Token como sustrato del RBAC; el IdP real es **Google
> Workspace**, la autorización se lee de `users`/`role_grants` en cada request, y la blacklist de
> `jti` en Valkey ya no existe. Su ALB además dice «filtro IP», que dejó de ser cierto
> (`inbound-cidrs: 0.0.0.0/0`).
>
> **Por qué no se arregló a mano:** la topología es un **SVG inline con coordenadas absolutas**
> escritas a mano, y los textos del panel viven aparte, en un array de JS. Corregir sólo el JS
> dejaría el diagrama contradiciendo al panel **dentro del mismo archivo** — un estado peor que
> el actual, que al menos está vencido de forma uniforme. Mientras tanto, la fuente de verdad es
> el `.md`.
>
> **Ojo con la instrucción de abajo:** «regenerá el HTML» **no tiene herramienta que la cumpla**.
> No hay generador en el repo (ni script, ni target de Taskfile, ni job de CI): este HTML se
> autoró a mano — de hecho `aws-architecture-dev.md` enlaza una versión hosteada como artifact.
> «Regenerar» hoy significa **volver a autorarlo**, y conviene saberlo antes de prometerlo.

## Notas

- Son estáticos: no requieren build ni servidor. GitLab NO los renderiza (muestra el HTML crudo); hay que **descargarlos y abrirlos** en un navegador, o servirlos con cualquier static server.
- Autocontenidos: todo el CSS y JS va inline, sin CDNs ni assets externos → funcionan offline.
