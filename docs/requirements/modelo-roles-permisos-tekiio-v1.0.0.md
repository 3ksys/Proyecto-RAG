# RAG Corporativo

> [!WARNING]
> **Documento superado.** Las definiciones de roles, permisos y sensibilidad de este archivo fueron
> reemplazadas por el requerimiento MVP1 de Tekiio de Septiembre 2026. Ante cualquier conflicto,
> gana la versión nueva:
>
> - [casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md](casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md)
> - [matriz-roles-permisos-por-area-tekiio-v1.0.0.md](matriz-roles-permisos-por-area-tekiio-v1.0.0.md)
>
> Se conserva como registro histórico del razonamiento, **no como línea base**.
## Modelo de Roles y Permisos

| | |
|---|---|
| **Versión** | 1.0.0 |
| **Fecha** | Agosto 2026 |
| **Estado** | Draft — pendiente de validación con Tekiio |
| **Origen** | `Tekiio - RAG Corporativo (Roles y Permisos).pdf` — documento provisto por Tekiio |
| **Clasificación** | Confidencial |
| **Scope** | Modelo inicial de control de acceso para el RAG corporativo |
| **Análisis técnico** | [analisis-implementacion-areas-sensibilidad.md](../planning/analisis-implementacion-areas-sensibilidad.md) |
| **Estructura de Drive** | [propuesta-estructura-drive-sensibilidad.md](../planning/propuesta-estructura-drive-sensibilidad.md) |

> **Sobre este archivo.** Las secciones 1 a 4 son la transcripción del documento original de
> Tekiio. La sección 5 (**Observaciones para validar con Tekiio**) **no forma parte del documento
> original**: son huecos y contradicciones detectados al transcribirlo, y cada uno bloquea una
> decisión de implementación.

---

## Índice

1. [Organigrama](#1-organigrama)
2. [Niveles de sensibilidad](#2-niveles-de-sensibilidad)
3. [Clasificación de fuentes por área](#3-clasificación-de-fuentes-por-área)
4. [Matriz de roles y permisos](#4-matriz-de-roles-y-permisos)
5. [Observaciones para validar con Tekiio](#5-observaciones-para-validar-con-tekiio) — *agregado, no original*

---

## Información del documento

**Propósito.** Este documento define un modelo inicial de control de acceso para el RAG
corporativo. El objetivo es que el sistema recupere y responda únicamente sobre información que el
usuario que consulta está autorizado a ver.

**Alcance del control.** El control de acceso se aplica en el momento del retrieval (filtrado
previo a la búsqueda), de modo que el modelo nunca recibe en su contexto fragmentos que el usuario
no puede ver.

---

## 1. Organigrama

```mermaid
flowchart TD
    DIR[DIRECCIÓN]

    DIR --- ARC[ARCOR]
    DIR --- TEC[TECNOLOGÍA]
    DIR --- CNA["COMERCIAL NORTE & ALIANZAS"]
    DIR --- CSU[COMERCIAL SUR]
    DIR --- MKT[MARKETING]
    DIR --- TH[TALENTO HUMANO]
    DIR --- ADM[ADM Y FINANZAS]
    DIR --- CS[CUSTOMER SUCCESS]
    DIR --- SD[SERVICE DELIVERY]
    DIR --- PCI[PROCESOS Y CONTROL INTERNO]

    ARC --- ARC1[Roll Out]
    ARC --- ARC2[Template]
    ARC --- ARC3[Soporte]
    ARC --- ARC4[Evolutivo]

    TEC --- TEC1[Producto]
    TEC --- TEC2[Desarrollo]
    TEC --- TEC3[QA]
    TEC --- TEC4[Aplicaciones y Seguridad]
    TEC --- TEC5["IA & Microproductos"]

    CNA --- CNA1[Venta LOCs]
    CNA --- CNA2[Alianzas]
    CNA --- CNA3[Ventas Norte]

    CSU --- CSU1[Ventas Sur]

    MKT --- MKT1[MKT]
    MKT --- MKT2[BDRs]

    TH --- TH1[RRHH]
    TH --- TH2[Selección]
    TH --- TH3[Capacitaciones]

    ADM --- ADM1[Finanzas]
    ADM --- ADM2[Administración]

    CS --- CS1[Atención al cliente]
    CS --- CS2[Preventa]
    CS --- CS3[Arquitectura]

    SD --- SD1[Localizaciones]
    SD --- SD2[Proyecto]
    SD --- SD3[Soporte]

    PCI --- PCI1[PMO CROSS]
    PCI --- PCI2[Procesos]
    PCI --- PCI3[Auditoría]
```

**Diez áreas de primer nivel** bajo Dirección. El diagrama original representa las sub-áreas como
cadenas verticales bajo cada área; acá se representan como hijas del área, que es la relación que
el diagrama expresa.

---

## 2. Niveles de sensibilidad

Toda la información que se ingesta al RAG se clasifica en uno de tres niveles.

| Nivel | Nombre | Descripción y ejemplos |
|---|---|---|
| **P** | Público interno | Accesible por cualquier empleado. Manuales, procesos, documentación técnica genérica, organigrama. |
| **R** | Restringido | Accesible por el área dueña y roles específicos. Pipelines comerciales, documentación de proyectos y cuentas, casos de soporte. |
| **C** | Confidencial | Acceso muy acotado; normalmente requiere aprobación de Dirección/Legal. Sueldos, legajos, datos personales, información financiera, contratos. |

---

## 3. Clasificación de fuentes por área

Inventario inicial de fuentes por área según el organigrama vigente, con su nivel de sensibilidad
sugerido.

| Área | Sub-áreas | Fuentes típicas | Nivel |
|---|---|---|---|
| **ARCOR** (cuenta dedicada) | Roll Out, Template, Soporte, Evolutivo | Documentación de la cuenta, entregables, configuraciones | R |
| | | Datos sensibles del cliente (contratos, accesos, credenciales) | C |
| **Tecnología** | Producto, Desa, QA, Aplicaciones y Seguridad, IA & Microproductos | Arquitectura, repos, documentación funcional/técnica, roadmap, BRD, propuestas | R |
| | Aplicaciones y Seguridad | Configuraciones de seguridad, accesos | C |
| **Comercial Norte & Alianzas** | Venta LOCs, Alianzas, Ventas Norte | Pipeline, propuestas, acuerdos con partners, cotizadores | R |
| | | Pricing, márgenes, condiciones de acuerdos | C |
| **Comercial Sur** | Ventas Sur | Pipeline, propuestas, cuentas de la región, cotizadores | R |
| | | Pricing, márgenes | C |
| **Marketing** | MKT, BDRs | Material público, campañas, brand, contenidos | P / R |
| | | Estrategia comercial, presupuestos de campaña | R |
| **Talento Humano** | RRHH, Selección, Capacitaciones | Manuales de inducción, políticas, organigrama, material de capacitación | P |
| | RRHH, Selección | Legajos, sueldos, evaluaciones, datos personales, procesos de selección | C |
| **Adm y Finanzas** | Finanzas, Administración | Políticas administrativas, procesos | P |
| | Finanzas | Facturación, costos, márgenes, información financiera | C |
| **Customer Success** | Atención al cliente, Preventa, Arquitectura | Casos, discovery, scopes, demos, doc. de arquitectura de solución | R |
| **Service Delivery Management** | Localizaciones, Proyecto, Soporte | Documentación LOC, casos de soporte, documentación funcional/técnica, BRD, GAPs, información de implementaciones | R |
| | Proyecto | Datos sensibles de clientes por proyecto (contratos, accesos) | C |

> **Nota de transcripción.** La prosa del documento original dice: *"La columna «A validar con»
> indica qué debe confirmarse con el responsable del área o con Dirección/Legal antes de
> ingestar."* **Esa columna no existe en la tabla del documento.** Ver observación 9.

---

## 4. Matriz de roles y permisos

Los permisos se definen **por rol, no por persona**. Cada usuario se asigna a uno o más roles, y el
RAG filtra el retrieval según los permisos del rol.

| Rol | P — Público interno | R — Restringido | C — Confidencial |
|---|---|---|---|
| **Equipo ARCOR** | Sí | ARCOR (Roll Out, Template, Soporte, Evolutivo) | Datos sensibles de la cuenta Arcor |
| **Tecnología** | Sí | Tecnología, Service Delivery Management | — |
| **Marketing** | Sí | Marketing, Comercial, Customer Success, Tecnología | Presupuestos de campaña |
| **Talento Humano** | Sí | Talento Humano | Legajos, sueldos, evaluaciones, selección |
| **Dirección** | Sí | Todas | Todas |
| **Seguridad** (Aplic. y Seg.) | Sí | Tecnología | Configuraciones de seguridad, accesos, secretos |
| **Comercial Norte & Alianzas** | Sí | Comercial Norte & Alianzas, Customer Success, Marketing | Pricing, márgenes (según política) |
| **Comercial Sur** | Sí | Comercial Sur, Customer Success, Marketing | Pricing, márgenes (según política) |
| **Adm y Finanzas** | Sí | Adm y Finanzas | Facturación, costos, márgenes |
| **Customer Success** | Sí | Customer Success, Service Delivery, Comercial (Norte y Sur), Tecnología, Marketing | — |
| **Service Delivery** | Sí | Service Delivery, Tecnología (doc. técnica/funcional), Customer Success | Datos sensibles de sus proyectos asignados\* |

\* El asterisco figura en el documento original **sin nota al pie asociada**. Ver observación 4.

**Once roles**, para **diez áreas** de primer nivel. Los nombres de rol no mapean uno a uno con los
nombres de área (ver observación 5).

---

## 5. Observaciones para validar con Tekiio

> Esta sección **no forma parte del documento original**. Son huecos y contradicciones detectados
> al transcribir, ordenados por impacto sobre el diseño.
>
> **13 observaciones, 11 abiertas.** La 8 quedó respondida por el propio documento. La 4 se reformuló:
> el modelado dejó de ser la duda, la duda es "por rol o por persona".

| # | Observación | Qué decisión bloquea |
|---|---|---|
| 1 | **"Procesos y Control Interno"** (PMO CROSS, Procesos, Auditoría) está en el organigrama (§1) pero **no tiene fila en el inventario (§3) ni rol en la matriz (§4)**. | Un área sin rol que la cubra deja su documentación inalcanzable para todos salvo Dirección. Hay que decidir si se agrega un rol o si el área no se ingesta. |
| 2 | El inventario (§3) clasifica *"Estrategia comercial, presupuestos de campaña"* como **R**, pero la matriz (§4) le otorga al rol Marketing **C** sobre *"Presupuestos de campaña"*. **El mismo dato en dos niveles.** | Define si el rol Marketing necesita grant de nivel C o si alcanza con R. |
| 3 | El rol **Marketing** recibe R sobre **Marketing, Comercial, Customer Success y Tecnología** — cuatro áreas, el rol más amplio después de Dirección. | Si es un error de transcripción del original, es una fuga de pipeline comercial y de documentación técnica. Requiere confirmación explícita, no inferencia. |
| 4 | **Service Delivery** tiene C = *"Datos sensibles de sus proyectos asignados\*"*, con asterisco y **sin nota al pie**. El §4 abre declarando que *"los permisos se definen por rol, no por persona"*, y **"asignados" es por persona**. | Es el único lugar donde el documento contradice su propio principio. La pregunta NO es cómo modelarlo — el alcance por sub-área ya lo expresa — sino **si ese acceso es del rol Service Delivery completo, o solo de las sub-áreas que cada persona tiene asignadas**. Las dos lecturas dan permisos distintos. |
| 5 | Los nombres de rol **no mapean uno a uno con áreas**: "Seguridad (Aplic. y Seg.)" es una **sub-área de Tecnología promovida a rol**; "Equipo ARCOR" nombra un área; "Dirección" es la raíz del organigrama. | Confirma que **rol y área son entidades distintas** — un rol otorga acceso a un *conjunto* de áreas por nivel — y no dos nombres para lo mismo. |
| 6 | Marketing figura como **"P / R"** para la misma fila de fuentes (material público, campañas, brand, contenidos). | Confirma que el nivel se asigna **por fuente**, no por área ni por tipo de fuente. Determina dónde vive el campo de sensibilidad. |
| 7 | Ningún rol otorga R sobre **ARCOR** salvo "Equipo ARCOR", pero Tecnología y Service Delivery documentan esa cuenta. | Puede ser correcto (cuenta dedicada con acceso acotado) o un hueco. |
| 8 | ~~¿Qué profundidad tiene el organigrama?~~ **RESPONDIDA por el documento mismo**: son dos niveles, Área → Sub-área, como titula el cuadro del §3. | Cerrada. La plataforma ya modela exactamente dos niveles, así que la jerarquía se resuelve con un solo salto y no hace falta expansión recursiva. Se deja registrada para que no se vuelva a preguntar. |
| 9 | La prosa de §3 describe una **columna "A validar con"** que **no existe en la tabla**. | Ese dato es justamente el que diría *quién aprueba* cada fuente antes de ingestarla. Si existe en otra versión del documento, hace falta pedirla. |
| 10 | El documento **no define qué pasa cuando un usuario tiene varios roles**. La §4 dice *"uno o más roles"* pero no la regla de combinación. | Es la decisión más importante del modelo: si los grants se **unen** (lo que el texto sugiere) o si un rol más específico **reemplaza** a uno más amplio. Las dos reglas dan resultados opuestos y la plataforma ya usa la segunda en otro eje. |
| 11 | El documento no define si un grant de nivel C sobre un área **implica** el nivel R sobre esa misma área. En todas las filas de la matriz un C viene acompañado de un R sobre la misma área, pero **no está declarado como regla**. | Si no se declara, una fila futura con C sin R crearía un acceso incoherente en silencio. |
| 12 | El documento no dice si los **títulos y nombres de documento** son sensibles, o solo su contenido. | Define si el listado de fuentes de un área debe filtrarse igual que el contenido. Hoy un listado expone nombres de documento. |
| 13 | El §2 define el nivel C como *"Acceso muy acotado; **normalmente requiere aprobación de Dirección/Legal**"*, pero el documento no dice **quién aprueba, cuándo, ni cómo queda registrado**. Se agrupa con la observación 9: las dos apuntan al mismo hueco de aprobación previa. | Es la diferencia entre otorgar un permiso confidencial con un registro de auditoría (quién lo dio y cuándo) y hacerlo con un estado de aprobación pendiente. La primera opción es barata y ya está soportada; la segunda es un flujo nuevo. Sin respuesta, otorgar un C queda indistinguible de otorgar un R. |
