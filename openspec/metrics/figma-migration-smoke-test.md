# Smoke test — migración de Figma

Checklist para verificar a mano lo que la migración construyó. Ordenado por **riesgo de que algo
esté roto**, no por pantalla: primero lo que toca datos reales, después lo que es solo presentación.

Cada ítem dice **qué esperar** y, cuando corresponde, **qué NO esperar** — varias cosas están
deliberadamente deshabilitadas o mockeadas, y confundir eso con un bug cuesta tiempo.

---

## 1. Lo que toca datos reales (mayor riesgo)

### 1.1 `/sources` — la página que se reestructuró sobre backend que funciona

Es el único lote que **reemplazó una página en producción**. Todo lo demás es nuevo.

- [ ] La tabla lista fuentes reales del proyecto activo.
- [ ] Columnas en este orden: **Documento · Formato · Proyecto · Fragmentos · Tipo · Estado ·
      Sincronización** (más `Acciones` con rol que tenga `DELETE`).
  - **ACTUALIZADO** por `sources-table-column-normalization-and-sorting`. El checklist anterior
    describía el mapeo viejo, hoy retirado: `Sincronización` llevaba **dos** chips en una celda
    (tipo + estado de ingesta) y `Estado` etiquetaba el **switch**. Ese mapeo era fiel a Figma y era
    la fuente de un defecto de nombres — el dropdown "Estado" filtraba `.status`, que se mostraba
    bajo el header `Sincronización`.
  - Hoy: `Tipo` y `Estado` son **una celda con un chip cada una**, y `Sincronización` es la columna
    del **switch**. El nombre y el dato coinciden en las tres.
- [ ] La columna `Proyecto` muestra el **proyecto activo en todas las filas**. Es correcto: el
  endpoint es por proyecto, no hay listado cruzado.
- [ ] El filtro **Estado** vive en la columna `Estado`, **no** en la toolbar, y filtra de verdad.
- [ ] Ordenar por `Documento`, `Formato`, `Fragmentos`, `Tipo` o `Estado` ordena **todo el
      conjunto**, no la página visible: cambiar el orden con más de una página debe cambiar qué
      filas trae la página 2.
- [ ] `Proyecto`, `Sincronización` y `Acciones` **NO** tienen control de orden (valor único, control
      sin backing, y no-dato respectivamente).
- [ ] Las fuentes sin formato ("Sin formato") quedan **últimas** al ordenar por `Formato`, en las
      dos direcciones.
- [ ] El buscador de la toolbar es **global**: buscar "pdf" encuentra una fila por su formato,
      aunque su nombre no contenga "pdf".
- [ ] La paginación muestra números **reales** ("1 - N de N"), no el "1 - 4 de 100" del diseño.
- [ ] **Borrado**: sigue funcionando, y solo aparece con rol que tenga `DELETE`
      (`org_admin`/`project_manager`). Con `analyst`/`qa`/`viewer` debe estar **ausente**, no
      deshabilitado. Esto era una regresión posible: el diseño no dibuja borrado y la página vieja
      sí lo tenía.
- [ ] **Crear fuente** funciona end-to-end contra el backend real.

**NO esperar:** el switch por fila hace algo (no hay endpoint de sincronización), ni que el filtro
`Proyecto` filtre entre proyectos (es el selector de proyecto activo).

### 1.2 Menú de conversación — borrado y renombrado

- [ ] En el sidebar, cada conversación tiene menú con **Renombrar** y **Eliminar**.
- [ ] Renombrar usa el flujo existente y persiste.
- [ ] Eliminar pide confirmación y **borra de verdad** (hard delete, endpoint real).
- [ ] La lista se actualiza sola después de borrar.
- [ ] Si borrás la conversación **abierta**, navega afuera.
- [ ] Mientras el borrado está en vuelo, el diálogo **no se puede descartar** con Escape.
- [ ] Borrar algo ya borrado no muestra error: un 404 se trata como éxito, a propósito.

**Falta a propósito:** el ítem **Compartir**, que el diseño sí tiene. Está bloqueado — abre un modal
que necesita un endpoint de destinatarios inexistente.

### 1.3 `/query` — el fix de W8

- [ ] Una consulta normal funciona.
- [ ] Un `project_id` que existe en el token pero no en la base responde **403 rápido**, sin pagar
      generación. Difícil de provocar a mano; si no se puede, alcanza con que la ruta normal ande.

---

## 2. Navegación

- [ ] El rail de módulos resalta **exactamente uno** por ruta. Antes resaltaba dos en `/chat`.
- [ ] `Agente de Soporte` → `/chat`; `Asistente de Proyecto` → `/project-assistant`.
- [ ] El menú de usuario tiene **Gestión de fuentes** y **Usuarios**, ambos navegan.
- [ ] `Roles y permisos` **no** está en el menú: su ruta no existe (queda para otro desarrollo).
- [ ] Logout funciona.

---

## 3. Pantallas nuevas, presentación con datos mock

Acá el criterio es **que se vea bien y no explote**. Nada persiste.

### 3.1 `/project-assistant`

- [ ] Sidebar propio con encabezado `ASISTENTE DE PROYECTO` y subtítulo de proyecto por fila.
- [ ] Navbar muestra `Proyecto: {nombre}`.
- [ ] Estado vacío: icono, `Elegí un proyecto para empezar`, bajada y tres chips de sugerencia.
- [ ] Click en un chip pasa al estado de carga con esa pregunta.
- [ ] Estado de carga: burbuja de pregunta a la derecha, spinner y `Procesando...`.
- [ ] Estado respondido: respuesta, badge de conteo, `Fundamentado en N fuente`, y los tres
      controles de feedback.
- [ ] El botón de fuentes abre el drawer.
- [ ] El badge de conteo tiene tooltip al foco.

### 3.2 `/users`

- [ ] Tabla con **Nombre · Email · Rol · Estado**, 7 filas mock.
- [ ] Pastillas de estado en sus tres variantes: **Activo · Inactivo · Pendiente**.
- [ ] Filtros **Rol** y **Responsable** filtran sobre la lista mock.
- [ ] `Nuevo usuario` abre el modal: Nombre, Email, Rol, switch `Activo`, y
      `Crear y enviar invitación`.
- [ ] El modal de **editar** tiene el Email **deshabilitado** y `Guardar cambios` **gris hasta que
      algo cambie** — tocá el switch y tiene que ponerse verde.

**NO esperar:** que nada se guarde (no hay backend de usuarios), ni que la flecha por fila navegue
(no hay pantalla de detalle en el diseño). Los roles que se ven son los **implementados**
(Administrador, Gerente de proyecto, Analista, QA, Lector), no los siete del diseño — decisión
tomada porque son los que RBAC puede autorizar.

---

## 4. Transversal

- [ ] **Nada en modo claro.** Cualquier superficie que se vea blanca o gris claro es un bug: la app
      es dark-only y hay guards que lo imponen en los tokens, pero no en un layout mal armado.
- [ ] Texto legible en toda pantalla nueva. El par de "Inactivo" del diseño medía 2,96:1 y se
      cambió por uno de 5,55:1; si algo se ve lavado, avisá.
- [ ] Con la ventana angosta, ninguna tabla desborda la página.

---

## Si algo falla

Los tres lugares donde está escrito el **por qué** de cada decisión:

- `openspec/metrics/figma-migration-ledger.json` — qué se construyó, qué está bloqueado y por qué.
- `openspec/metrics/sdd-cycle-times.jsonl` — tiempos, tokens y hallazgos por sub-lote.
- El docstring de cada componente — las desviaciones del diseño están explicadas ahí, con el
  argumento y el cambio barato para revertirlas.
