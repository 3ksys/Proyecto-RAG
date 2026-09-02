# RAG Tekiio
## Casos de uso: Áreas, Proyectos y Roles y permisos

| | |
|---|---|
| **Versión** | 1.0.0 |
| **Fecha** | Septiembre 2026 |
| **Alcance** | MVP1 |
| **Estado** | Vigente — reemplaza definiciones anteriores |
| **Preparado por** | Mica Van Kooten (Tekiio) |
| **Origen** | `casos-de-uso-rag-tekiio.md.pdf` — documento provisto por Tekiio |
| **Clasificación** | Confidencial |
| **Matriz de permisos** | [matriz-roles-permisos-por-area-tekiio-v1.0.0.md](matriz-roles-permisos-por-area-tekiio-v1.0.0.md) |

> **Sobre este archivo.** Las secciones 1 a 4 son la transcripción del documento original de
> Tekiio. La sección 5 (**Observaciones para validar**) **no forma parte del documento original**:
> son huecos, contradicciones con el modelo previo y decisiones de implementación detectadas al
> transcribirlo.

> **Este documento tiene precedencia.** Reemplaza las definiciones de Áreas / Sub-áreas /
> Sensibilidad, roles y permisos, y casos de uso que estaban en:
> [modelo-roles-permisos-tekiio-v1.0.0.md](modelo-roles-permisos-tekiio-v1.0.0.md),
> [analisis-implementacion-areas-sensibilidad.md](../planning/analisis-implementacion-areas-sensibilidad.md),
> [propuesta-estructura-drive-sensibilidad.md](../planning/propuesta-estructura-drive-sensibilidad.md)
> y [docs/planning/use-cases/](../planning/use-cases/). Ante conflicto, gana este archivo.

---

## 1. Áreas

### Modelo de datos

Cada Área tiene:

- Nombre
- N Sub-áreas — **dato informativo**: no filtra contenido ni permisos en MVP1
- **Exactamente 3 carpetas fijas**, vinculadas a Google Drive: `Público interno`, `Restringido`,
  `Confidencial`
- **3 Niveles fijos** (1, 2 y 3), creados automáticamente con el área. No se dan de alta ni se
  eliminan: solo se configuran (ver sección 3)

### Reglas

- Las 3 carpetas por área son fijas — no se agregan, quitan ni renombran.
- Una carpeta puede quedar **sin vincular** a Drive. Esto **no es un estado de error** ni bloquea
  nada: el sistema simplemente no encuentra contenido ahí hasta que se vincule. La responsabilidad
  es de la carpeta, no del rol que consulta.
- El usuario solo ve, como opción de consulta, las áreas donde su Nivel tiene acceso a **al menos
  una** de las 3 carpetas.
- Un área puede consultarse de forma puntual, o el usuario puede elegir el modo **General**, que
  consulta sobre todas las áreas a las que tiene acceso simultáneamente.

### Casos de uso

#### UC-A1 — Alta de área

- **Actor:** Admin
- **Flujo:** Admin crea el área cargando solo el nombre. Se generan automáticamente las 3 carpetas
  (sin vincular) y los 3 Niveles (sin permisos configurados).
- **Post-condición:** el área queda disponible para configurar sub-áreas, vincular carpetas y
  configurar los permisos de cada Nivel.

#### UC-A2 — Vincular carpeta de Drive

- **Actor:** Admin
- **Flujo:** desde el detalle del área, Admin pega el link de una carpeta de Drive para una de las
  3 sensibilidades.
- **Validación:** el sistema verifica que el link sea accesible. Si falla, muestra error y **no
  guarda** el vínculo.
- **Nota:** se puede cambiar la carpeta vinculada en cualquier momento sin restricción.

#### UC-A3 — Alta/edición de sub-área

- **Actor:** Admin
- **Flujo:** alta simple de nombre. **No dispara ninguna lógica de permisos.**

#### UC-A4 — Consulta sobre un área específica

- **Actor:** Miembro de área cuyo Nivel tiene al menos una carpeta habilitada en esa área
- **Flujo:** el usuario elige el área desde la pantalla de inicio o desde "Nueva consulta". La
  búsqueda **se limita a las carpetas de esa área que el Nivel del usuario tiene habilitadas**.

#### UC-A5 — Consulta en modo General

- **Actor:** Miembro de área (cualquiera, siempre disponible)
- **Flujo:** el usuario elige "General". La búsqueda cruza todas las áreas y carpetas a las que su
  Nivel tiene acceso, sin necesidad de elegir una por una.

---

## 2. Proyectos

### Definición

Agrupador de conversaciones, análogo a "Proyectos" en Claude. **No representa un cliente ni una
entidad de negocio** — es organización personal del usuario.

### Reglas (confirmadas en reunión — MVP1)

- Los proyectos son **estrictamente personales**. Solo los ve, edita y gestiona el usuario que los
  creó.
- **No son compartibles**, bajo ningún criterio (ni mismo área, ni mismo nivel). Esto reemplaza
  cualquier definición anterior donde el proyecto se compartía por área — esa versión queda
  descartada.
- Un proyecto puede agrupar conversaciones de **distintas áreas** — no está atado a una sola.
- **Eliminar un proyecto no elimina conversaciones.** Solo deshace el agrupamiento; las
  conversaciones vuelven al historial general del usuario, intactas.
- Una conversación puede quitarse individualmente de un proyecto sin afectar el resto del
  agrupamiento.

### Casos de uso

#### UC-P1 — Crear proyecto

- **Actor:** Miembro de área cuyo Nivel tiene habilitado el permiso "Crear proyectos"
- **Flujo:** el usuario ingresa un nombre. **No hay paso de configuración de compartido** — el
  proyecto nace personal.
- Si el permiso está deshabilitado, la acción "Nuevo proyecto" **no debe estar disponible en la
  UI** para ese usuario.

#### UC-P2 — Nueva consulta dentro de un proyecto

- **Actor:** dueño del proyecto
- **Flujo:** desde el detalle del proyecto, botón "Nueva consulta para este proyecto" → lleva a la
  pantalla de elección de área (General o una en particular) → la conversación resultante queda
  asociada al proyecto.

#### UC-P3 — Quitar conversación de un proyecto

- **Actor:** dueño del proyecto
- **Flujo:** acción de quitar con modal de confirmación. La conversación **persiste** en el
  historial general.

#### UC-P4 — Eliminar proyecto

- **Actor:** dueño del proyecto
- **Flujo:** confirmación explicando que solo se elimina el agrupamiento, no el contenido. Las
  conversaciones vuelven al historial general.

---

## 3. Roles y permisos

### Modelo de datos

Dos tipos de usuario, **mutuamente excluyentes**:

| Tipo | Atributos | Alcance |
|---|---|---|
| **Administrador** | Ninguno adicional (checkbox "Es administrador" en el alta) | No tiene Área, Sub-área ni Nivel. Sus permisos se configuran en una pantalla propia (ver regla abajo). |
| **Miembro de área** | Área, Sub-área (informativa), Nivel (1, 2 o 3) | Acceso determinado por la configuración de su Nivel dentro de su Área. |

### Reglas

- **Admin es un único rol fijo** (no hay variantes en MVP1), pero sí tiene una **pantalla propia de
  configuración de permisos**, separada de la matriz por Área. Esa pantalla lista todos los
  permisos de administración disponibles (alta de áreas, vinculación de carpetas, gestión de
  usuarios, auditoría, integraciones, etc.) como checkboxes editables. **Por default vienen todos
  tildados ("on")**, pero el cliente puede destildar alguno si quiere acotar qué puede hacer un
  Admin.
- Los Niveles (1, 2, 3) son fijos y existen automáticamente en toda área (no se crean ni se
  eliminan), pero su **configuración de permisos es 100% independiente por área**. El Nivel 1 de
  Tecnología **no hereda ni comparte** configuración con el Nivel 1 de Marketing — son registros
  separados aunque tengan el mismo número.
- **Todo caso de uso de un Miembro de área está condicionado a que su Nivel tenga habilitado el
  permiso correspondiente.** No hay acciones "libres" para un Miembro de área — cada capacidad
  (compartir, crear proyecto, gestionar fuentes, etc.) depende de que esté tildada en la
  configuración de su combinación Área + Nivel. Esto se aplica de forma **transversal** a todos los
  casos de uso de esta sección y de la de Proyectos.
- Por cada combinación **Área + Nivel** se configura:
  1. **Acceso a carpetas propias** — checkbox por sensibilidad (Público interno / Restringido /
     Confidencial) del área a la que pertenece el nivel.
  2. **Acceso a otras áreas** — checkbox por sensibilidad, para cada una de las demás áreas.
  3. **Permisos de uso de plataforma** — checkboxes independientes por nivel: crear proyectos,
     compartir conversaciones, agregar/desactivar fuentes propias, marcar respuestas/fuentes como
     "no relevante", ver información de consumo (tokens/costo). Estos vienen con una configuración
     default pre-cargada, pero son **completamente editables** — el cliente puede activar o
     desactivar cualquiera de estos permisos para cualquier Nivel de cualquier Área.
- Los Niveles tienen un **alias opcional** (ej. "Nivel 1 · Gerente"), visible únicamente como dato
  de apoyo en el selector de nivel durante el alta de usuario. **No tiene efecto funcional.**
- **No hay validación cruzada** entre "acceso otorgado" y "carpeta vinculada". Se puede marcar
  acceso a una carpeta que todavía no tiene Drive vinculado — simplemente no devolverá resultados
  hasta que se vincule. **El sistema no debe bloquear ni advertir sobre esto en la matriz de
  permisos.**

### Regla crítica — Compartir conversaciones

Una conversación **solo puede compartirse entre usuarios que coincidan exactamente en Área Y
Nivel**.

- **Ejemplo válido:** Usuario A (Tecnología, Nivel 1) puede compartir con Usuario B (Tecnología,
  Nivel 1).
- **Ejemplo inválido:** Usuario A (Tecnología, Nivel 1) **no** puede compartir con Usuario C
  (Tecnología, Nivel 2) ni con Usuario D (Marketing, Nivel 1) — coincidir en área sola, o en nivel
  solo, **no alcanza**.

Esta regla **reemplaza** cualquier definición anterior que hablara de compartir "por área"
únicamente.

### Casos de uso

#### UC-R1 — Alta de usuario

- **Actor:** Admin
- **Flujo:** carga nombre, apellido, email. Tilda o no "Es administrador".
  - Si tilda: **no** se muestran campos de Área/Sub-área/Nivel. Usuario queda como Admin.
  - Si no tilda: se muestran y son **obligatorios**: Área, Sub-área, Nivel.
- **Post-condición:** se envía email con link de activación.

#### UC-R2 — Configurar permisos de un Nivel

- **Actor:** Admin
- **Flujo:** Admin entra a Roles y permisos → selecciona un Área → selecciona un Nivel (tab,
  siempre existen los 3) → edita las 3 tablas de permisos (carpetas propias, otras áreas, permisos
  de plataforma) → guarda.
- **Validación:** **ninguna** — todos los checkboxes son libres, sin restricciones cruzadas.

#### UC-R2b — Configurar permisos de Admin

- **Actor:** Admin
- **Flujo:** desde un botón aparte ("Configuración de Admin", **fuera del listado de áreas**), se
  accede a una pantalla con todos los permisos de administración disponibles como checkboxes.
- **Default:** todos los permisos vienen tildados ("on") al momento de la entrega del MVP.
- El Admin puede destildar cualquiera de estos permisos para acotar las capacidades del rol Admin
  **en general** (afecta a todos los usuarios marcados como administrador, ya que es un único rol,
  no hay variantes).

#### UC-R3 — Compartir una conversación (caso válido)

- **Actor:** Miembro de área con el permiso "Compartir conversaciones" habilitado en su Nivel
- **Flujo:** el buscador del modal de compartir **solo debe devolver usuarios con Área y Nivel
  idénticos** al usuario que comparte.
- **Nota para desarrollo:** el filtro de búsqueda de usuarios en este modal debe aplicarse
  **server-side** (`Área = X AND Nivel = Y`), **no** mostrar todos los usuarios y filtrar en el
  cliente.

#### UC-R4 — Intento de compartir fuera de Área+Nivel

- No debería ser posible llegar a este caso desde la UI (el buscador ya filtra), pero si se llega
  vía API directamente, debe **rechazarse con un error explícito**, no fallar silenciosamente.

#### UC-R5 — Usuario sin permiso de compartir

- Si el Nivel del usuario tiene destildado "Compartir conversaciones", la acción de compartir **no
  debe estar disponible en la UI** para ese usuario en ninguna conversación.

---

## 4. Glosario rápido para desarrollo

| Término | Significa |
|---|---|
| **Área** | Unidad organizacional principal. Tiene 3 carpetas fijas. |
| **Sub-área** | Dato informativo dentro de un área. **No filtra nada en MVP1.** |
| **Nivel** | 1, 2 o 3. Configuración de acceso, **independiente por cada área**. |
| **P / R / C** | Público interno / Restringido / Confidencial — las 3 sensibilidades de carpeta. |
| **Proyecto** | Agrupador **personal** de conversaciones. **No se comparte.** |
| **Admin** | Tipo de usuario fuera del esquema Área/Nivel, con permisos propios configurables en una pantalla aparte (default: todos on). |
| **Gating por permiso** | Regla transversal: ninguna acción de un Miembro de área está disponible si su Nivel no la tiene tildada explícitamente. |

---

## 5. Observaciones para validar

> Esta sección **no forma parte del documento de Tekiio**. Cada punto bloquea o condiciona una
> decisión de implementación.

### 5.1 Colisión de nombre: "Proyecto" ya existe en la base y significa otra cosa

La tabla `projects` ya existe en el schema y **hoy no modela un agrupador de conversaciones**. El
término "Proyecto" de este documento es un concepto nuevo y distinto.

Las dos acepciones no pueden convivir bajo el mismo nombre. Hay que decidir entre renombrar el
concepto existente o darle otro nombre al nuevo, y la decisión arrastra migración de schema, RLS y
API. **Es la decisión de arquitectura más cara de este requerimiento.**

### 5.2 P/R/C es un conjunto de booleanos independientes, no una jerarquía

La sección 3 es explícita: los checkboxes son libres y **no hay validación cruzada**. Eso significa
que `Restringido` **no implica** `Público interno`, y que un Nivel puede tener `C` sin `R`.

Está medido sobre la matriz provista: **25 de las celdas Área→Área otorgan R y/o C sin otorgar P**.
No es un error aislado, es el patrón dominante — así que la implementación **no debe** derivar P/R/C
por jerarquía ni "rellenar hacia abajo".

Ver el detalle en
[matriz-roles-permisos-por-area-tekiio-v1.0.0.md](matriz-roles-permisos-por-area-tekiio-v1.0.0.md).

### 5.3 El modo General y el usuario sin ningún acceso

Regla de la sección 1: el usuario solo ve las áreas donde su Nivel tiene **al menos una** carpeta
habilitada. Pero UC-A5 dice que General está **"siempre disponible"** para cualquier Miembro de
área.

Falta definir el caso borde: un Miembro de área cuyo Nivel no tiene **ninguna** carpeta habilitada
en **ninguna** área. General le queda disponible pero no puede devolver nada. Hay que decidir si se
muestra vacío, si se bloquea la consulta, o si ese estado se previene en el alta de usuario.

### 5.4 "Fuentes propias" no está definido en este documento

La sección 3 lista el permiso *"agregar/desactivar fuentes propias"*, pero el documento no define
qué es una fuente propia en el nuevo modelo, ni cómo se relaciona con las 3 carpetas fijas de Drive.
Si el contenido del área viene de Drive, hay que aclarar dónde vive una fuente que un Miembro
agrega por su cuenta y con qué sensibilidad queda clasificada.

### 5.5 Verificación del link de Drive: alcance de la validación

UC-A2 pide que "el sistema verifique que el link sea accesible". Falta definir qué cuenta como
accesible: que la URL esté bien formada, que la carpeta exista, o que la **service account** del
sistema tenga permiso de lectura efectivo sobre ella. Solo la tercera evita que la ingesta falle
después, y es la única que requiere una llamada real a la API de Drive.

### 5.6 Compartir por Área+Nivel: qué pasa cuando el usuario cambia de nivel

La regla crítica define quién puede recibir una conversación **en el momento de compartir**. No
define qué pasa con una conversación ya compartida cuando el receptor cambia de Área o de Nivel, o
cuando su Nivel pierde el acceso a las carpetas que sustentan las citas de esa conversación.

Las dos opciones tienen consecuencias distintas y hay que elegir explícitamente:
**revocación retroactiva** (se evalúa en cada lectura) o **snapshot** (lo compartido queda
compartido). El modelo anterior de este repo había resuelto compartir **por copia/snapshot**; hay
que confirmar si esa decisión sigue en pie bajo la regla nueva.

### 5.7 Los permisos de Admin son globales al rol, no por usuario

UC-R2b es explícito: destildar un permiso de Admin **afecta a todos los usuarios administradores**.
Consecuencia operativa a validar con el cliente: un Admin puede destildarse a sí mismo —y a todos
los demás— el permiso de "gestión de usuarios" o el de acceso a esa misma pantalla, dejando el
sistema sin forma de volver atrás desde la UI. Hay que decidir si existe un permiso mínimo no
destildable, o un procedimiento de recuperación.
---

## 6. Comparación con el Figma V2 y resoluciones

> Esta sección **no forma parte del documento de Tekiio**. Registra el cruce entre este documento,
> la matriz y el Figma de la V2, más las decisiones que el cliente tomó sobre las contradicciones
> que aparecieron.

El Figma de la V2 **vive en el mismo archivo** que la migración V1
(`fileKey 7325bmdNoMfqj4s4vtkvyV`, página `902:11743`). No es un archivo nuevo: se agregaron
secciones al final.

### 6.1 Secciones nuevas del Figma

| Nodo | Sección | Pantallas |
|---|---|---|
| `2392:16823` | Proyectos | 7 (`proyectos`, `detalle proyecto`, 5 × `tus consultas`) |
| `2411:33335` | Areas | 3 |
| `2436:47719` | detalle rol - admin | 1 (frame nuevo dentro de Roles y permisos) |

Los node ids (2392+, 2411+, 2436+) son muy posteriores a los de la V1 (906–943), lo que confirma
que son recientes.

> **Corrección al repo.** `openspec/metrics/figma-migration-ledger.json` afirma que el frame
> `943:23176` (`detalle rol - area`) modelaba un CMS de Localizaciones de otro producto. **Esa
> afirmación quedó obsoleta**: el frame fue reescrito para la V2 y hoy modela exactamente el RAG
> (tabs Nivel 1/2/3, acceso a carpetas propias P/R/C, acceso a otras áreas por sensibilidad).
> Verificado por screenshot el 2026-09-02.

### 6.2 Contradicciones y su resolución

| # | Contradicción | Resolución (2026-09-02) |
|---|---|---|
| 1 | El Figma etiqueta el permiso como *"Compartir conversaciones **con el equipo del área**"*; este documento exige coincidencia exacta en **Área Y Nivel** | **Gana este documento.** Área **Y** Nivel exactos. El label del Figma es precisamente la redacción que la regla crítica declara superada, y hay que corregirlo en el diseño. |
| 2 | El bloque "PERMISOS DE USO DENTRO DEL ÁREA" del Figma tiene **4** permisos; este documento lista **5** | **Se agrega el faltante**: `agregar/desactivar fuentes propias`. Son **5** permisos de plataforma. Queda pendiente definir qué es una fuente propia (ver 5.4). |
| 3 | El Figma renderiza el bloque "ADMINISTRACIÓN GENERAL" (6 permisos de administración) **dentro** de la pantalla de Área + Nivel, mientras este documento los ubica en una pantalla separada para el tipo Administrador | **Gana este documento.** Administración general es **exclusiva del Administrador**: el bloque sale de la pantalla de Área + Nivel y vive solo en la pantalla de Admin. Hay que corregirlo en el diseño. Ver 6.4. |
| 4 | La lista de Áreas pinta `0 de 3 carpetas` en **rojo** y 1/3–2/3 en ámbar; este documento dice que una carpeta sin vincular **no es un estado de error** | **Gana este documento.** No es estado de error: la UI **no debe** usar color de error ni de advertencia para el conteo de carpetas vinculadas. |

### 6.3 Hallazgos que ninguna de las dos fuentes escritas revelaba

Aparecieron al mirar el Figma y siguen **sin resolver**.

#### 6.3.1 La tabla "Acceso a otras áreas" no escala, pero el problema es solo de pantalla

La lista de Áreas pagina `1 - 4 de 100`. Ese número es casi con seguridad **placeholder del
mockup** —el selector dice "Rows por página: 4" mientras la pantalla renderiza 9 filas— así que no
se puede leer como requerimiento. Pero la pregunta que abre es real para cualquier cantidad de
áreas por encima de unas 20.

Vale separar dónde duele y dónde no, porque no es lo mismo:

| Capa | Costo con N áreas | Con N=9 | Con N=100 |
|---|---|---|---|
| Almacenamiento **disperso** (solo los accesos otorgados) | ~12% de 9N² | **85 filas** | ~10.500 filas |
| Almacenamiento **denso** (todas las combinaciones) | 9N² | 729 filas | 90.000 filas |
| Payload de `/me` (un usuario) | N × 3 booleanos | 27 | 300 |
| **Pantalla de configuración** | N × 3 checkboxes por Nivel | **27** | **300** |

La base no es el problema: ni 90.000 filas mueven la aguja en Postgres. El payload tampoco.

**El problema es exclusivamente la pantalla de administración**: 300 checkboxes por Nivel, tres
Niveles por área, editados a mano. Con las 9 áreas del Excel la pantalla cierra; con 100 se vuelve
inusable, y ni este documento ni la matriz dicen cómo se navegaría.

**Consecuencia de modelado, independiente de cuántas áreas haya:** los accesos se guardan
**dispersos** —solo las filas otorgadas— y la ausencia de fila significa "sin acceso". La matriz
provista tiene **85 accesos sobre 729 celdas (11,7%)**, así que un modelo denso materializaría
casi 90% de filas en `false` sin aportar nada.

**Pendiente de decidir:** si la cifra de 100 es real. Si lo es, la tabla necesita su propia
búsqueda y paginación, y conviene un default explícito ("sin acceso a ninguna otra área") para no
obligar a recorrer 100 filas en el alta de cada Nivel.

#### 6.3.2 Los checkboxes del Figma no son los datos de la matriz

Para **Tecnología / Nivel 1**, la matriz otorga `ARCOR (P·R·C)` y `Service Delivery Management (R)`.
El Figma muestra `ARCOR (P)`, `Comercial Norte (P)`, `Comercial Sur (P)` y `SDM (P·R)`.

Es data de mockup. **La configuración default se siembra desde el JSON de la matriz, nunca desde el
Figma.**

#### 6.3.3 Nombres de área que no coinciden entre fuentes — RESUELTO

El Excel decía `Alta y Finanzas` y el Figma dice `Administración y Finanzas`.

**Resuelto el 2026-09-02: vale el del Figma**, el del Excel era un typo.

La corrección **no se hizo editando el Excel**: ese archivo es el artefacto original provisto por
el cliente y se conserva intacto como evidencia. La normalización vive en
`scripts/gen-matriz-roles-permisos.py`, en un mapa `ALIAS_AREAS` explícito, y el generador tiene un
`assert` que falla si el Excel se corrige en origen y el mapa queda obsoleto. El documento de la
matriz declara la normalización aplicada en su encabezado.

#### 6.3.4 "Nombre del nivel" editable: qué consecuencias trae — RESUELTO

El Figma muestra dos campos: `Nombre del nivel` (editable, con valor "Nivel 1") y
`Alias (opcional)`. Este documento solo contempla el alias, y define los Niveles como **fijos**.

Tener los dos campos trae cuatro consecuencias concretas:

1. **Rompe la comparabilidad entre áreas.** La matriz está indexada por `(Área, Nivel N)`. Si el
   nombre es editable por área, el Nivel 1 de Tecnología puede llamarse "Gerencia" mientras el de
   Marketing sigue siendo "Nivel 1", y deja de existir la frase "todos los Nivel 1". Toda lectura
   transversal —auditoría, reportes, la propia matriz— pierde su clave.
2. **Dos campos para un mismo trabajo, sin autoridad definida.** El alias ya existe justamente
   para poner "Gerente", y este documento lo define como **sin efecto funcional**, visible solo en
   el selector de nivel del alta de usuario (UC-R1). Con un nombre editable encima, hay que decidir
   cuál gana en el selector, en el modal de compartir y en cualquier reporte — y esa clase de
   ambigüedad se resuelve distinto en cada pantalla.
3. **La identidad tiene que seguir siendo el número, editable o no.** Si el nombre fuera la
   identidad, renombrar un Nivel invalidaría todas las referencias de accesos y de usuarios
   asignados. El número 1/2/3 debe permanecer como clave estable.
4. **Habilita nombres que se contradicen con el orden.** Nada impediría llamar "Nivel 3" al Nivel 1
   de un área, y la UI los muestra en un orden que sugiere jerarquía (ver 3.3 de la matriz, donde
   dos áreas ya rompen la monotonía de accesos entre niveles).

**Resuelto el 2026-09-02: el nombre del Nivel queda FIJO**, derivado del número, y el **alias**
queda editable — que es exactamente lo que dice la sección 3 de este documento.

Consecuencia para el diseño: el campo `Nombre del nivel` de `943:23176` deja de ser editable y pasa
a ser texto de solo lectura. El único campo editable del bloque "Información general" es el alias.

#### 6.3.5 El mockup usa nombres de cliente como proyectos personales

El sidebar lista `Ripio` y `Tienda Nube` bajo "PROYECTOS". La sección 2 de este documento dice
explícitamente que un Proyecto **no representa un cliente ni una entidad de negocio**. Es data de
mockup, pero es exactamente la confusión que el documento previene, así que conviene cambiarla en
el diseño para que no se propague.

### 6.4 Administración general — RESUELTO

El bloque tiene 6 permisos: crear/editar/eliminar áreas, vincular o cambiar carpetas de Drive,
crear y editar subáreas, configurar roles y permisos de **cualquier** área, crear/editar/desactivar
usuarios, y asignar área/subárea/nivel a cada usuario.

Tal como está dibujado —dentro de la pantalla de Área + Nivel— un Nivel cualquiera podría recibir
"crear, editar y eliminar áreas" y "configurar roles y permisos de cualquier área". Ese segundo
permiso es una **escalada de privilegios**: quien lo tenga puede editar su propio Nivel y otorgarse
el resto.

**Resuelto el 2026-09-02: Administración general es exclusiva del Administrador.**

El bloque **sale** de la pantalla de Área + Nivel. Un Nivel de Miembro de área configura
únicamente sus tres cosas: acceso a carpetas propias, acceso a otras áreas, y los 5 permisos de
uso dentro del área. Esto es lo coherente con la exclusividad de tipos de usuario de la sección 3,
y cierra la escalada de privilegios del párrafo anterior.

**Consecuencias:**

- El diseño hay que corregirlo: el bloque "ADMINISTRACIÓN GENERAL" no va en `943:23176`
  (`detalle rol - area`). Su lugar es `2436:47719` (`detalle rol - admin`).
- La pantalla de Admin es la única que puede otorgar los 6 permisos de administración, y por
  UC-R2b afecta a **todos** los usuarios administradores a la vez, porque Admin es un rol único
  sin variantes.
- Queda en pie la observación 5.7: un Admin puede destildarse a sí mismo —y a todos los demás— el
  permiso de gestión de usuarios o el de acceso a esa pantalla, dejando el sistema sin vuelta
  atrás desde la UI. Con Administración general concentrada en un solo rol, ese riesgo es ahora el
  **único** camino de bloqueo total, así que la decisión sobre un permiso mínimo no destildable
  pasa a ser más urgente, no menos.
- La autorización del backend puede tratar los 6 permisos de administración como un eje separado
  del de Área + Nivel, en vez de como filas de la misma tabla de grants.
### 6.5 Revisión de las 10 pantallas restantes

Revisadas por screenshot el 2026-09-02. Los hallazgos de más abajo **no están resueltos** salvo
donde se indique.

#### 6.5.1 `2436:47719` Configuración Admin

Coincide con UC-R2b en lo estructural: título "Configuración Admin", link "Volver a roles y
permisos", los 6 permisos de Administración general y los 4 de uso, todos tildados por default.

Cuatro problemas:

1. **El Admin recibe acceso de contenido a las 9 áreas × P/R/C, todo tildado.** El bloque se llama
   "ACCESO A CARPETAS DE ÁREAS". La sección 3 de este documento describe la pantalla de Admin como
   la lista de **permisos de administración**, y **no autoriza acceso de contenido en ningún
   lado**. Tal como está, el Admin lee `Confidencial` de todas las áreas por default: es el grant
   de datos más amplio del sistema y no tiene respaldo documental. **Pendiente de decidir.**
2. El subtítulo del bloque dice *"Qué puede ver **este nivel** dentro de las carpetas de las demás
   áreas"* — texto copiado de la pantalla de Área + Nivel. El Admin **no tiene Nivel**.
3. Aparece el bloque "PERMISOS DE USO DENTRO DEL ÁREA" en la pantalla de Admin, que no tiene área.
   Es el **espejo** de la contradicción 3 de la tabla 6.2: si Administración general es exclusiva
   del Admin por la exclusividad de tipos de usuario, entonces los permisos de uso de Miembro
   deberían salir de la pantalla de Admin por la misma lógica. **Pendiente de decidir.**
4. El label "Compartir conversaciones con el equipo del área" y la lista de solo **4** permisos se
   repiten acá. Las correcciones 1 y 2 de la tabla 6.2 hay que aplicarlas en **dos** pantallas
   (`943:23176` y `2436:47719`), no en una.

#### 6.5.2 `2413:35248` y `2422:45947` Detalle de área

Son el **mismo frame en dos estados** (`Confidencial` pasa de `Pendiente` a `Vinculada`). Las 3
cards fijas P/R/C con botón "Cambiar" / "Vincular carpeta" coinciden con UC-A2, y acá el estado sin
vincular se llama **"Pendiente" en ámbar**, que es más fiel a la regla de la sección 1 que el
`0 de 3 carpetas` en **rojo** de la pantalla de lista (contradicción 4 de la tabla 6.2).

**El texto descriptivo de las carpetas afirma política que el sistema no implementa.** Es el
problema más caro de esta pantalla, porque el lector de ese copy es justamente quien configura los
permisos:

| Carpeta | Dice | Por qué es falso |
|---|---|---|
| `Confidencial` | "Acceso limitado al **nivel más alto** del área" | El acceso es libremente configurable por Área + Nivel sin validación cruzada, y la matriz tiene **Service Delivery Management / Nivel 3** con `Confidencial` |
| `Público interno` | "puede consultar **cualquier persona** de Tekiio, sin restricciones" | `P` es un checkbox que puede estar apagado; la matriz tiene 25 celdas que otorgan `R`/`C` **sin** `P` |

Además:

- **Subáreas**: el Figma tiene un ícono de **borrar** por fila, que UC-A3 no menciona; y UC-A3 pide
  **edición**, que el Figma no tiene. Desalineado en los dos sentidos.
- **No existe control para renombrar un área** en ninguna pantalla. UC-A1 solo cubre el alta.
- Data dummy: el área se llama `Procesos y Control Interno`, que **no está** entre las 9 de la
  matriz ni en la pantalla de lista.

#### 6.5.3 `2392:16824` Proyectos y `2395:20846` Detalle de proyecto

La lista tiene cards con nombre y fecha, menú de tres puntos, "Ordenar por: Última actualización" y
botón "+ Nuevo proyecto". El detalle tiene la barra "Nueva consulta para este proyecto", que
coincide con UC-P2.

- **Hay un "fijar" (pin) que la sección 2 no contempla.** Las cards fijadas son las que aparecen en
  el sidebar: `Ripio` y `Tienda Nube` sí, `Arcor` no. Es funcionalidad nueva sin requirement.
- **"General" se persiste como scope de la conversación.** En el detalle, cada conversación muestra
  su área, y una dice `General`. No es solo un modo de búsqueda: es un valor almacenado, así que el
  modelo necesita representarlo explícitamente (nulo o centinela), no derivarlo.
- **Faltan tres controles** que la sección 2 exige: quitar conversación del proyecto (UC-P3 la pide
  con modal de confirmación), eliminar proyecto (UC-P4) y renombrar. El menú de tres puntos de la
  card puede alojar los dos últimos, pero hay que confirmarlo.
- "Ordenar por última actualización" implica un campo de orden que **tiene que viajar en la
  respuesta**, o el cliente no puede reproducir el orden.
- Data dummy peligrosa: hay un proyecto llamado **`Arcor`**, y `ARCOR` es una de las 9 áreas. Un
  proyecto personal con el nombre de un área es exactamente la confusión que la sección 2 previene.

#### 6.5.4 El flujo de consulta: 5 variantes de `tus consultas`

Las cinco son un storyboard de un mismo flujo, no cinco pantallas distintas:

| Nodo | Estado |
|---|---|
| `2402:26727` | Vacío, con 3 chips de preguntas sugeridas y "Enviar" deshabilitado |
| `2402:26928` | Igual, con el campo enfocado y la pregunta tipeada |
| `2402:27114` | Enviada, spinner "Procesando...", el título de la conversación ya asignado |
| `2403:27326` | Respuesta completa con fuente citada y chips de seguimiento |
| `2408:32938` | Idéntica a la anterior, **sin** el chip de proyecto en el breadcrumb |

**Hallazgo nuevo, y el más importante de este lote: la cita expone la sensibilidad y una
subcarpeta.** El texto es literal:

> Está ubicada en: **Comercial Sur → Restringido → Propuestas comerciales**

Eso son **tres** niveles, y el tercero no existe en este documento. La sección 1 dice que cada área
tiene exactamente 3 carpetas fijas vinculadas a Drive, pero no dice nada sobre la estructura
**dentro** de esas carpetas. Consecuencias:

1. La ingesta tiene que **preservar la ruta relativa** de cada documento bajo la carpeta vinculada,
   no solo la carpeta de origen.
2. La respuesta expone al usuario la **clasificación de sensibilidad** de la fuente. Eso es una
   decisión de producto que no estaba escrita: es información sobre cómo está clasificado el
   material, no solo sobre su contenido.

Otros puntos del flujo:

- El selector de área vive en el navbar como `Área de consulta: Comercial Sur ⌄`, y persiste
  durante la conversación. En ninguna captura aparece desplegado, así que **no se puede confirmar
  si oculta las áreas donde el Nivel no tiene ninguna carpeta habilitada**, que es la regla de la
  sección 1.
- Hay una fila de `👍 👎 ⓘ` bajo la respuesta, candidata a ser "marcar como no relevante". No hay
  variante con el permiso deshabilitado, así que **no se puede verificar el gating** que la sección
  3 exige.
- `2403:27326` y `2408:32938` difieren únicamente en que el chip de proyecto está oculto en la
  segunda, con el mismo intercambio de pregunta y respuesta. Puede ser una variante intencional
  (mismo flujo iniciado sin proyecto) o un olvido de sincronización entre mocks. **A confirmar con
  diseño.**
- No aparece ninguna acción de compartir, ni de ver consumo, ni de agregar fuente en estas
  pantallas, así que no hay nada que contradiga la regla de Área + Nivel acá.

#### 6.5.5 Vocabulario que no coincide entre la UI y este documento

| La UI dice | Este documento dice |
|---|---|
| `Rol: Soporte técnico` (header, en todas las pantallas) | El eje es **Nivel** (1/2/3) dentro de un **Área**. "Soporte técnico" no es ninguno de los dos |
| `Todas` (etiqueta de área en el historial del sidebar) | El modo se llama **General** |
| `Área de consulta` | **Área** |

El primero es el que más importa: si "Rol" y "Nivel" son el mismo concepto, hay que unificar el
término antes de implementar; si son distintos, falta definir el segundo.

#### 6.5.6 Resoluciones de este lote

Todas resueltas el 2026-09-02.

| # | Pregunta | Resolución |
|---|---|---|
| 1 | ¿El Admin tiene acceso de contenido a todas las áreas × P/R/C? | **Sí.** Por default el Admin accede a toda la información disponible, en cualquier sensibilidad. Queda para más adelante evaluar si se restringe. |
| 2 | ¿Los 4 permisos de uso de Miembro salen de la pantalla de Admin? | **Sí.** El bloque "PERMISOS DE USO DENTRO DEL ÁREA" se quita de `2436:47719`. |
| 3 | ¿Se corrige el copy de las 3 carpetas? | **Sí.** Los textos que afirman política que el modelo no implementa se reescriben (ver 6.5.2). |
| 4 | ¿El "fijar" proyecto entra en el MVP1? | **Sí.** Es alcance del MVP1 y necesita requirement propio. |
| 5 | ¿La ingesta preserva la ruta relativa dentro de la carpeta de Drive? | **Sí.** |
| 6 | ¿Se le muestra al usuario la sensibilidad de la fuente? | **No.** |
| 7 | ¿"Rol" y "Nivel" son el mismo concepto? | **Sí.** Son el mismo concepto con dos nombres. |

---

## 7. Consecuencias de las resoluciones

> Esta sección **no forma parte de los documentos de Tekiio**. Son los efectos que las decisiones
> del 2026-09-02 arrastran sobre el modelo de datos y la implementación, y que no son evidentes
> leyendo las resoluciones por separado.

### 7.1 Las resoluciones 5 y 6 juntas exigen recortar la ruta, no solo omitir un campo

Las dos decisiones son coherentes entre sí, pero interactúan de una forma que hay que escribir
explícitamente porque el camino ingenuo filtra la clasificación.

La cita del Figma es `Comercial Sur → Restringido → Propuestas comerciales`. El segmento del medio
**es** la carpeta de sensibilidad: las 3 carpetas fijas son el primer nivel dentro del área, así que
la ruta relativa de todo documento **empieza** por `Público interno`, `Restringido` o
`Confidencial`.

Entonces "no mostrar la sensibilidad" **no es omitir un campo aparte**: es recortar el primer
segmento de la ruta que se acaba de decidir preservar. Mostrar la ruta relativa tal cual expone la
clasificación. La cita del ejemplo queda:

> Está ubicada en: Comercial Sur → Propuestas comerciales

**Regla de implementación:** la ruta relativa se **almacena completa** (resolución 5) y se
**muestra sin su primer segmento** (resolución 6). El recorte va en la capa de presentación, y hay
que cubrirlo con un test: es exactamente la clase de detalle que se pierde al reimplementar la vista
más adelante.

### 7.2 La resolución 1 obliga a que el Admin sea un sujeto con su propio conjunto de accesos

Si el Admin accede a todo **por default** pero eso es una configuración —la pantalla tiene los
checkboxes, y la decisión dice "luego vemos si lo restringimos"—, entonces el Admin **tiene** un
conjunto de accesos por área y sensibilidad, igual que un Nivel.

Consecuencia de modelado: la tabla de accesos **no puede estar indexada solo por `(área, nivel)`**.
Necesita un sujeto que pueda ser tanto una combinación Área+Nivel como el rol Admin. Como Admin es
un rol único y global (sección 3), es **un** conjunto de accesos para todos los administradores, no
uno por usuario.

Si en cambio el acceso total del Admin se implementara como un atajo en código
(`if es_admin: ver_todo`), los checkboxes de la pantalla serían decorativos — y este repo ya pagó
una vez por estructura inerte: `app.current_project_ids` es una variable de sesión que **ninguna
policy lee**. No repetirlo: o los checkboxes son reales desde el día uno, o no se dibujan.

### 7.3 La resolución 7 abre una segunda colisión de vocabulario

`Rol` = `Nivel` resuelve la ambigüedad de producto, pero crea un choque con el código, del mismo
tipo que el de `projects` (ver 5.1) y hoy más grande en cantidad de archivos.

En el código, `Role` es un enum de 5 valores —`org_admin`, `project_manager`, `analyst`, `qa`,
`viewer`— documentado como *"RBAC role within a project"*, y es lo que persiste la tabla
`role_grants`. Nada de eso es un Nivel: no hay números, no hay independencia por área, no hay
sensibilidad.

Con la resolución 7, la palabra "rol" pasa a significar **Nivel** en el producto, mientras en el
código sigue significando el enum viejo. Radio medido: **47 archivos** del backend y **56** del
frontend mencionan `role`.

**Pendiente de decidir**, y conviene resolverlo en el mismo ciclo que el rename de `projects` →
`collections`, porque las dos son la misma clase de deuda y tocan los mismos archivos: si el término
que sobrevive en la UI es "Rol", en el código el eje nuevo debería llamarse `level` y el enum viejo
retirarse explícitamente, no quedar conviviendo con un nombre que ya significa otra cosa.

### 7.4 La resolución 4 necesita un requirement que hoy no existe

"Fijar" un proyecto entra en el MVP1, pero ninguno de los documentos provistos lo describe. Del
Figma se puede leer el comportamiento observado —las cards fijadas son las que aparecen en el
sidebar— pero no las reglas:

- ¿Hay un máximo de proyectos fijados?
- ¿El orden entre fijados es manual o por última actualización?
- ¿Fijar es un permiso de plataforma, o una capacidad libre de cualquier dueño de proyecto?

Como es estrictamente personal igual que el proyecto, no toca el eje de permisos de contenido, así
que no bloquea nada del modelo de acceso. Pero necesita su propio requirement antes de
implementarse.
