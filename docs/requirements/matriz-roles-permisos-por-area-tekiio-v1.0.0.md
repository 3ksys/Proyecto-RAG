# RAG Tekiio
## Matriz de roles y permisos por Área y Nivel

| | |
|---|---|
| **Versión** | 1.0.0 |
| **Fecha** | Septiembre 2026 |
| **Alcance** | MVP1 |
| **Estado** | Vigente — reemplaza definiciones anteriores |
| **Origen** | `Roles y permisos por Area - RAG Tekiio.xlsx` — provisto por Tekiio |
| **Nombres normalizados** | `Alta y Finanzas` → `Administración y Finanzas` |
| **Clasificación** | Confidencial |
| **Casos de uso** | [casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md](casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md) |
| **Datos legibles por máquina** | [matriz-roles-permisos-por-area-tekiio-v1.0.0.json](matriz-roles-permisos-por-area-tekiio-v1.0.0.json) |

> **Generado desde el Excel, no transcripto a mano.** Las tablas de la sección 2, el conteo de
> la 3.4 y el JSON adjunto salen del mismo parseo del archivo original, así que no puede haber
> divergencia entre este documento y la fuente. El generador vive en
> `scripts/gen-matriz-roles-permisos.py` y falla si el Excel cambia de forma.

> La sección 3 (**Anomalías**) **no forma parte del Excel**: son observaciones derivadas de
> analizarlo, y cada una necesita confirmación del cliente.

---

## 1. Cómo se lee

La matriz define, para cada combinación **Área + Nivel** (la fila), a qué **sensibilidades de
qué áreas** (la columna) ese nivel tiene acceso.

- **P / R / C** = `Público interno` / `Restringido` / `Confidencial`.
- Son **tres booleanos independientes, no una jerarquía**: `R` no implica `P`. Ver 3.1.
- Cada área tiene 3 Niveles fijos, y la configuración de un Nivel es **independiente por área**:
  el Nivel 1 de Tecnología no comparte nada con el Nivel 1 de Marketing.

| Dimensión | Valor |
|---|---|
| Áreas | 9 |
| Niveles por área | 3 (fijos) |
| Combinaciones Área+Nivel | 27 |
| Celdas booleanas | 27 × 27 = **729** |
| Accesos otorgados (`True`) | **85** (11.7%) |

---

## 2. Matriz

### ARCOR

| Nivel | Área propia | Acceso a otras áreas |
|---|---|---|
| Nivel 1 | P·C | — |
| Nivel 2 | P·R·C | — |
| Nivel 3 | P | — |

### Tecnología

| Nivel | Área propia | Acceso a otras áreas |
|---|---|---|
| Nivel 1 | P·R·C | ARCOR (P·R·C), Service Delivery Management (R) |
| Nivel 2 | P·R | Service Delivery Management (R) |
| Nivel 3 | P | — |

### Comercial Norte & Alianzas

| Nivel | Área propia | Acceso a otras áreas |
|---|---|---|
| Nivel 1 | P·R·C | Marketing (R), Customer Success (R) |
| Nivel 2 | P·R | Marketing (R), Customer Success (R) |
| Nivel 3 | P | — |

### Comercial Sur

| Nivel | Área propia | Acceso a otras áreas |
|---|---|---|
| Nivel 1 | P·R·C | Marketing (R), Customer Success (R) |
| Nivel 2 | P·R | Marketing (R), Customer Success (R) |
| Nivel 3 | P | — |

### Marketing

| Nivel | Área propia | Acceso a otras áreas |
|---|---|---|
| Nivel 1 | P·R·C | Tecnología (R·C), Comercial Norte & Alianzas (R·C) |
| Nivel 2 | P·R | Tecnología (R), Comercial Norte & Alianzas (R) |
| Nivel 3 | P | — |

### Talento Humano

| Nivel | Área propia | Acceso a otras áreas |
|---|---|---|
| Nivel 1 | P·R·C | — |
| Nivel 2 | P·R | — |
| Nivel 3 | P | — |

### Administración y Finanzas

| Nivel | Área propia | Acceso a otras áreas |
|---|---|---|
| Nivel 1 | P·R·C | — |
| Nivel 2 | P·R | — |
| Nivel 3 | P | — |

### Customer Success

| Nivel | Área propia | Acceso a otras áreas |
|---|---|---|
| Nivel 1 | P·R·C | Tecnología (R), Comercial Norte & Alianzas (R), Comercial Sur (R), Marketing (R) |
| Nivel 2 | P·R | Tecnología (R), Comercial Norte & Alianzas (R), Comercial Sur (R), Marketing (R) |
| Nivel 3 | P | — |

### Service Delivery Management

| Nivel | Área propia | Acceso a otras áreas |
|---|---|---|
| Nivel 1 | P·R·C | Tecnología (R) |
| Nivel 2 | P·R | Tecnología (R) |
| Nivel 3 | P·C | Tecnología (C) |

---

## 3. Anomalías detectadas

> Ninguna de estas anomalías es **ilegal** según el modelo: los casos de uso dicen
> explícitamente que los checkboxes son libres y que **no hay validación cruzada**. Se listan
> porque hay que confirmar que son intencionales y no errores de carga, y porque condicionan
> cómo se implementa la resolución de permisos.

### 3.1 `R` y/o `C` otorgados sin `P` — el patrón dominante

Ocurre en **25 celdas Área→Área**. No es un error aislado: es la forma habitual en
que el Excel otorga acceso cruzado.

**Consecuencia de implementación:** el resolvedor de permisos **no debe** derivar `P/R/C` por
jerarquía ni rellenar hacia abajo. Si se implementa como jerarquía, estas celdas otorgan
acceso a `Público interno` que el cliente no pidió.

**A confirmar con el cliente:** ¿es deliberado que un nivel pueda leer `Restringido` de un
área sin poder leer su `Público interno`?

### 3.2 `C` otorgado sin `R` — no monótono dentro de la misma área

Ocurre en **3 celdas** sobre 729:

| Área + Nivel | Área destino | P | R | C |
|---|---|---|---|---|
| ARCOR / Nivel 1 | ARCOR | ✓ | · | ✓ |
| Service Delivery Management / Nivel 3 | Tecnología | · | · | ✓ |
| Service Delivery Management / Nivel 3 | Service Delivery Management | ✓ | · | ✓ |

Estas son más llamativas que las de 3.1: dan acceso al material **más** sensible negando el
intermedio. A diferencia de 3.1, no siguen un patrón, así que son las candidatas más
probables a error de carga.

### 3.3 Ruptura de monotonía entre Niveles de la misma área

En 7 de las 9 áreas el acceso decrece con
el número de nivel (`Nivel 1 ⊇ Nivel 2 ⊇ Nivel 3`).
2 áreas rompen esa regla:

| Área | Ruptura | El nivel inferior tiene y el superior no |
|---|---|---|
| ARCOR | `Nivel 2 ⊄ Nivel 1` | ARCOR (R) |
| Service Delivery Management | `Nivel 3 ⊄ Nivel 2` | Service Delivery Management (C), Tecnología (C) |

**A confirmar:** si el número de Nivel representa jerarquía organizacional (1 = más alto),
estas filas dicen que un cargo más bajo ve material que su superior no ve. Si el número es solo
un identificador sin orden implícito, no hay nada que corregir — pero entonces la UI
no debería presentarlos en un orden que sugiera jerarquía.

### 3.4 Conteo de accesos por combinación

Útil como control de regresión al cargar los defaults: si el seed no reproduce estos números,
algo se perdió en la carga.

| Área | Nivel 1 | Nivel 2 | Nivel 3 |
|---|---|---|---|
| ARCOR | 2 | 3 | 1 |
| Tecnología | 7 | 3 | 1 |
| Comercial Norte & Alianzas | 5 | 4 | 1 |
| Comercial Sur | 5 | 4 | 1 |
| Marketing | 7 | 4 | 1 |
| Talento Humano | 3 | 2 | 1 |
| Administración y Finanzas | 3 | 2 | 1 |
| Customer Success | 7 | 6 | 1 |
| Service Delivery Management | 4 | 3 | 3 |

Total: **85** accesos otorgados sobre 729 celdas posibles.

---

## 4. Lo que esta matriz NO define

El Excel cubre únicamente el eje **acceso a carpetas por Área + Nivel**. Los casos de uso
definen dos ejes más que **no tienen datos en este archivo** y necesitan default explícito:

1. **Permisos de uso de plataforma** por Área + Nivel — crear proyectos, compartir
   conversaciones, agregar/desactivar fuentes propias, marcar como "no relevante", ver consumo
   (tokens/costo). Los casos de uso dicen que vienen "con una configuración default
   pre-cargada", pero **esa configuración default no está en ningún documento provisto**.
2. **Permisos de administración** del rol Admin — el default está definido en prosa
   (todos `on`), pero la lista completa de permisos no: los casos de uso la dan como ejemplo
   abierto ("alta de áreas, vinculación de carpetas, gestión de usuarios, auditoría,
   integraciones, etc."). Hay que cerrar la lista antes de implementar la pantalla.

Además, el Excel usa 9 áreas concretas de Tekiio. Son **datos de seed, no schema**: las áreas
se dan de alta por UI (UC-A1) y la matriz tiene que funcionar con cualquier cantidad.
