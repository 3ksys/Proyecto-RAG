# docs/interactives

Vistas **HTML interactivas** de la documentación — autocontenidas (CSS + JS inline, sin dependencias externas). Se abren directo en el browser (doble click o `Open with…`).

> **Fuente de verdad:** el Markdown en `docs/` (versionado, revisable en MR, renderiza en GitLab). Estos HTML son **snapshots interactivos** de esa documentación. Si cambia la arquitectura o los costos, actualizá el `.md` correspondiente y regenerá el HTML.

| Archivo | Documento fuente | Descripción |
|---------|------------------|-------------|
| [`aws-architecture-dev.html`](./aws-architecture-dev.html) | [`../architecture/aws-architecture-dev.md`](../architecture/aws-architecture-dev.md) | Arquitectura AWS del entorno dev (B8): servicios clickeables con detalle funcional + desglose de costos reales |

## Notas

- Son estáticos: no requieren build ni servidor. GitLab NO los renderiza (muestra el HTML crudo); hay que **descargarlos y abrirlos** en un navegador, o servirlos con cualquier static server.
- Autocontenidos: todo el CSS y JS va inline, sin CDNs ni assets externos → funcionan offline.
