# Propuesta — estructura de Drive, áreas y dónde vive la sensibilidad

> [!WARNING]
> **Documento superado.** Las definiciones de estructura de Drive y sensibilidad de este archivo fueron
> reemplazadas por el requerimiento MVP1 de Tekiio de Septiembre 2026. Ante cualquier conflicto,
> gana la versión nueva:
>
> - [casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md](../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md)
> - [matriz-roles-permisos-por-area-tekiio-v1.0.0.md](../requirements/matriz-roles-permisos-por-area-tekiio-v1.0.0.md)
>
> Se conserva como registro histórico del razonamiento, **no como línea base**.

| | |
|---|---|
| **Versión** | 1.1.0 |
| **Fecha** | Agosto 2026 |
| **Estado** | Propuesta — **para validar con Tekiio** |
| **Requerimiento** | [modelo-roles-permisos-tekiio-v1.0.0.md](../requirements/modelo-roles-permisos-tekiio-v1.0.0.md) |
| **Análisis técnico** | [analisis-implementacion-areas-sensibilidad.md](analisis-implementacion-areas-sensibilidad.md) |
| **Clasificación** | Confidencial |

> **Para qué es este documento.** El §3 del requerimiento describe un inventario de fuentes por área
> con su nivel de sensibilidad, pero no dice **cómo se organiza eso en Drive**, **en qué nivel de la
> jerarquía se configura el nivel** ni **cómo se refleja en la plataforma**. Esta propuesta lo hace
> explícito para que Tekiio la confirme o la corrija antes de construir.
>
> Las preguntas a validar están en §5. El resto es la propuesta.

---

## 1. Los cinco niveles

```mermaid
flowchart TD
    D["Drive — raíz"]
    D --> A["Carpeta de ÁREA<br/>(ARCOR, Tecnología, …)"]
    A --> SA["Carpeta de SUB-ÁREA<br/>(Roll Out, Template, …)"]
    SA --> F["Carpeta de FUENTE<br/>acá se configura el NIVEL"]
    F --> DOC["Archivos = DOCUMENTOS<br/>heredan el nivel de su carpeta"]
    DOC --> CH["Fragmentos<br/>(los genera la plataforma)"]

    style F stroke-width:4px
```

**La carpeta de FUENTE es la única donde se configura la sensibilidad.** Todo lo que está adentro
—archivos y subcarpetas— hereda ese nivel.

---

## 2. Equivalencia con el requerimiento

| En Drive | En el requerimiento de Tekiio | En la plataforma | ¿Lleva nivel? |
|---|---|---|---|
| Carpeta de primer nivel | **Área** (§1 organigrama, §3 col. 1) | `areas` | no |
| Subcarpeta | **Sub-área** (§1, §3 col. 2) | `projects` | no |
| Sub-subcarpeta | **Fuente típica** (§3 col. 3) | `sources` | **SÍ — P / R / C** |
| Archivo | *(no nombrado en el documento)* | `documents` | hereda |
| — | — | `chunks` | hereda |

**El nivel se configura una sola vez, en la carpeta de fuente.** Nadie clasifica archivo por archivo.

Esto es lo que hace posible la ingesta automática: cuando el worker encuentre un archivo nuevo en una
carpeta, ya sabe qué nivel corresponde. Si el nivel viviera en el archivo, el worker no tendría de
dónde deducirlo y quedaría sin clasificar.

---

## 3. La estructura de carpetas

La carpeta de fuente **cuelga de la sub-área**. Ejemplo con los datos reales del §3:

```
ARCOR/                                          ← ÁREA
├── Roll Out/                                   ← SUB-ÁREA
│   ├── Documentación de la cuenta      [R]     ← FUENTE (lleva el nivel)
│   │   ├── entregable-v3.pdf                   ← DOCUMENTO (hereda R)
│   │   └── configuracion-inicial.xlsx          ← DOCUMENTO (hereda R)
│   └── Datos sensibles del cliente     [C]     ← FUENTE
│       └── contrato-marco.pdf                  ← DOCUMENTO (hereda C)
├── Template/
│   └── Documentación de la cuenta      [R]     ← no toda sub-área tiene todos los niveles
├── Soporte/
│   ├── Documentación de la cuenta      [R]
│   └── Datos sensibles del cliente     [C]
└── Evolutivo/
    └── Documentación de la cuenta      [R]
```

Las otras dos áreas donde el §3 muestra **niveles mezclados en la misma sub-área**:

| Área | Sub-área | Carpetas de fuente propuestas | Nivel |
|---|---|---|---|
| **Tecnología** | Aplicaciones y Seguridad | Arquitectura, repos, doc. funcional/técnica | R |
| | | Configuraciones de seguridad, accesos | **C** |
| **Talento Humano** | RRHH | Manuales de inducción, políticas, organigrama | P |
| | | Legajos, sueldos, evaluaciones, datos personales | **C** |
| | Capacitaciones | Material de capacitación | P |

**Esta tabla es la razón por la que el nivel no puede vivir en la sub-área**: "Aplicaciones y
Seguridad" y "RRHH" tienen contenido de dos niveles distintos al mismo tiempo. Si el nivel estuviera
en la sub-área, habría que elegir uno solo y el otro quedaría mal clasificado.

---

## 4. Cómo se configura en la plataforma

### 4.1 Qué se da de alta, y en qué orden

La jerarquía se crea de arriba hacia abajo, porque cada nivel necesita que exista el de arriba:

```mermaid
flowchart LR
    P1["1 · Alta de ÁREA"]
    P2["2 · Alta de SUB-ÁREA<br/>dentro del área"]
    P3["3 · Alta de FUENTE<br/>+ se elige el NIVEL"]
    P4["4 · Entran los DOCUMENTOS<br/>subida manual o worker"]
    P5["5 · Fragmentos e índice"]

    P1 --> P2 --> P3 --> P4 --> P5

    style P3 stroke-width:4px
```

| Paso | Pantalla | Qué se ingresa | Quién |
|---|---|---|---|
| 1 | **Administración › Áreas** | Nombre del área | Administrador |
| 2 | **Administración › Áreas** → detalle del área | Nombre de la sub-área | Administrador |
| 3 | **Administración › Áreas** → detalle de la sub-área | Nombre de la fuente + **nivel P/R/C** + (a futuro) carpeta de Drive | Administrador |
| 4 | **Fuentes** | El archivo, si es subida manual — ninguno si lo trae el worker | Analista o worker |
| 5 | — | Nada: la plataforma fragmenta e indexa sola | Automático |

**El nivel se elige en el paso 3 y nunca más.** Los pasos 4 y 5 lo heredan.

### 4.2 Fase 1 — sin Drive todavía

La estructura se da de alta a mano y los archivos se suben desde la pantalla de Fuentes. Es lo que se
construye primero, y **ya deja el modelo completo funcionando**: el nivel se configura, el retrieval
lo respeta, y cada rol ve solo lo que le corresponde.

Una fuente creada así tiene **un documento** — el archivo subido. Nada cambia en el modelo, así que
la Fase 2 no obliga a rehacer nada de esto.

### 4.3 Fase 2 — conexión con Drive

Acá está el ahorro real, y es la razón por la que la convención de carpetas importa: **la plataforma
lee el árbol y propone la estructura.**

```mermaid
flowchart TD
    R["Se conecta UNA carpeta raíz de Drive"]
    R --> L["La plataforma lee el árbol"]
    L --> PR["Propone Áreas, Sub-áreas y Fuentes<br/>a partir de los nombres de carpeta"]
    PR --> H["El administrador SOLO asigna el nivel<br/>a cada carpeta de fuente"]
    H --> W["El worker ingesta y sincroniza"]

    style H stroke-width:4px
```

El reparto del trabajo es el que corresponde: **la máquina deduce la estructura, la persona
clasifica.** El nivel es lo único que no se puede inferir del nombre de una carpeta, así que es lo
único que se pide a mano.

Sin la convención de carpetas el descubrimiento no es posible y hay que mapear cada carpeta una por
una: para ARCOR sola son 1 área + 4 sub-áreas + 6 fuentes = **11 objetos** cargados a mano.

### 4.4 Qué pasa cuando cambia algo en Drive

| Cambio en Drive | Efecto en la plataforma |
|---|---|
| Se agrega un archivo a una carpeta de fuente | Entra como documento nuevo y **hereda el nivel de la carpeta** |
| Se borra un archivo | Se da de baja el documento y sus fragmentos |
| Se modifica un archivo | Se reingesta **solo ese documento**, no toda la carpeta |
| Se agrega una carpeta de fuente | Se propone como fuente nueva y **queda pendiente de nivel** — no se ingesta hasta que alguien lo asigne |
| Se mueve un archivo entre carpetas de fuente | Cambia de nivel, porque el nivel es de la carpeta |

La cuarta fila es la regla de seguridad importante: **una carpeta sin nivel asignado no se ingesta.**
Nunca se elige un nivel por defecto en nombre de nadie — un default es exactamente el mecanismo por
el cual un documento confidencial termina marcado como público.

### 4.5 Cómo se traduce al acceso

Una vez configurado, el nivel de la carpeta es lo que decide qué ve cada persona:

```mermaid
flowchart LR
    U["Usuario consulta"] --> RO["Sus roles"]
    RO --> G["Áreas y sub-áreas habilitadas<br/>+ nivel máximo en cada una"]
    G --> FIL["Filtro previo a la búsqueda"]
    FIL --> RES["Solo los fragmentos<br/>que puede ver"]
    RES --> LLM["El modelo responde<br/>sobre eso y nada más"]
```

El filtro se aplica **antes** de la búsqueda, así que el modelo nunca recibe en su contexto un
fragmento que el usuario no puede ver — que es exactamente lo que pide el apartado *"Alcance del
control"* del requerimiento.

---

## 5. Preguntas a validar con Tekiio

| # | Pregunta | Por qué importa |
|---|---|---|
| 1 | ¿Las filas de **"Fuentes típicas"** del §3 son **carpetas reales** en Drive, o una descripción de los tipos de documento que hay? | Si son carpetas, el nivel se configura ahí y el modelo queda cerrado. Si son una descripción, hay que definir qué carpeta lleva el nivel. |
| 2 | ¿Confirman que **el nivel se configura por carpeta y los archivos lo heredan**? | Es la única forma en que la ingesta automática puede clasificar sin que alguien toque archivo por archivo. |
| 3 | ¿La estructura de carpetas de §3 refleja cómo trabajan hoy, o la documentación **no se separa por sub-área** en la práctica? | Define si el árbol propuesto se puede aplicar sobre el Drive actual o hay que reorganizarlo primero. |
| 4 | El §3 marca Marketing como **"P / R"** en la misma fila. ¿Son dos carpetas distintas, una P y otra R? | Un mismo conjunto no puede tener dos niveles: hay que partirlo. |
| 5 | El §2 dice que el nivel C *"requiere aprobación de Dirección/Legal"*. ¿Quién aprueba, y **asignar nivel C debería requerir un permiso especial**? | Define si asignar el nivel es una acción de administrador común o necesita un paso de aprobación. |

La lista completa de observaciones sobre el documento original está en
[modelo-roles-permisos-tekiio-v1.0.0.md §5](../requirements/modelo-roles-permisos-tekiio-v1.0.0.md).
