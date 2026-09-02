"""Genera el markdown y el JSON de la matriz de roles/permisos desde el Excel de Tekiio.

Se genera en vez de transcribirse a mano porque es la fuente de verdad de autorizacion:
una divergencia entre el documento y el Excel seria invisible.
"""

import json
import pathlib

import openpyxl

# Normalizacion de nombres de area.
#
# El Excel y el Figma no coinciden en un nombre. El cliente decidio (2026-09-02) que vale el
# del Figma, porque el del Excel es un typo. El Excel es el artefacto original provisto por el
# cliente y NO se edita: la correccion vive aca, explicita y auditable, y el assert de abajo
# falla si el Excel se corrige en origen y este mapa queda obsoleto.
ALIAS_AREAS = {
    "Alta y Finanzas": "Administración y Finanzas",
}

# Rutas ancladas al repo, no al cwd: la tarea del Taskfile corre con
# `uv run --directory apps/backend`, asi que un path relativo no resuelve.
# Mismo idiom que scripts/validate-ci-yaml.py:51.
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
REQ = REPO_ROOT / "docs" / "requirements"

SRC = REQ / "Roles y permisos por Area - RAG Tekiio.xlsx"
OUT_MD = REQ / "matriz-roles-permisos-por-area-tekiio-v1.0.0.md"
OUT_JSON = REQ / "matriz-roles-permisos-por-area-tekiio-v1.0.0.json"

wb = openpyxl.load_workbook(SRC, data_only=True)
ws = wb.worksheets[0]
rows = [list(r) for r in ws.iter_rows(values_only=True)]
area_hdr, prc = rows[2], rows[3]

# Fila 3 = area destino (merge horizontal: solo la primera columna del grupo trae el nombre)
# Fila 4 = sensibilidad P/R/C dentro de cada grupo
cols = []
cur = None
for i, v in enumerate(area_hdr):
    if i >= 2 and v and str(v).strip():
        cur = str(v).strip()
    if i >= 2 and prc[i] in ("P", "R", "C"):
        cols.append((cur, prc[i], i))

# Aplicar la normalizacion ANTES de construir cualquier indice, para que el nombre corregido
# sea el unico que circula por el documento y el JSON.
aplicados = set()
cols_norm = []
for a, s, i in cols:
    if a in ALIAS_AREAS:
        aplicados.add(a)
        a = ALIAS_AREAS[a]
    cols_norm.append((a, s, i))
cols = cols_norm

assert aplicados == set(ALIAS_AREAS), (
    f"ALIAS_AREAS quedo obsoleto: no se encontraron en el Excel {set(ALIAS_AREAS) - aplicados}. "
    "Si el Excel ya trae el nombre corregido, sacar esa entrada del mapa."
)

areas = []
for a, _, _ in cols:
    if a not in areas:
        areas.append(a)

data = {}
order = []
cur_area = None
for r in rows[4:]:
    if r[0] and str(r[0]).strip():
        cur_area = str(r[0]).strip()
    niv = str(r[1]).strip() if r[1] else None
    if not niv:
        continue
    cur_area_norm = ALIAS_AREAS.get(cur_area, cur_area)
    order.append((cur_area_norm, niv))
    data[(cur_area_norm, niv)] = {(a, s): (r[i] is True) for a, s, i in cols}

# Guardas: si el Excel cambia de forma, fallar fuerte en vez de generar un documento incompleto.
assert len(areas) == 9, f"areas={len(areas)}"
assert len(cols) == 27, f"cols={len(cols)}"
assert len(order) == 27, f"filas={len(order)}"
assert set(n for _, n in order) == {"Nivel 1", "Nivel 2", "Nivel 3"}

MID = "·"        # punto medio
DASH = "—"       # em dash
SUPSET = "⊇"     # superset-or-equal
NSUBSET = "⊄"    # not subset
CHECK = "✓"
TIMES = "×"


def sens(cell, target):
    return "".join(s for s in "PRC" if cell[(target, s)])


def fmt(letters):
    return MID.join(letters) if letters else DASH


L = []
w = L.append

w("# RAG Tekiio")
w("## Matriz de roles y permisos por " + "Área y Nivel")
w("")
w("| | |")
w("|---|---|")
w("| **Versión** | 1.0.0 |")
w("| **Fecha** | Septiembre 2026 |")
w("| **Alcance** | MVP1 |")
w("| **Estado** | Vigente " + DASH + " reemplaza definiciones anteriores |")
w("| **Origen** | `Roles y permisos por Area - RAG Tekiio.xlsx` " + DASH + " provisto por Tekiio |")
w("| **Nombres normalizados** | " + ", ".join(f"`{k}` → `{v}`" for k, v in ALIAS_AREAS.items()) + " |")
w("| **Clasificación** | Confidencial |")
w("| **Casos de uso** | [casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md](casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md) |")
w("| **Datos legibles por máquina** | [matriz-roles-permisos-por-area-tekiio-v1.0.0.json](matriz-roles-permisos-por-area-tekiio-v1.0.0.json) |")
w("")
w("> **Generado desde el Excel, no transcripto a mano.** Las tablas de la sección 2, el conteo de")
w("> la 3.4 y el JSON adjunto salen del mismo parseo del archivo original, así que no puede haber")
w("> divergencia entre este documento y la fuente. El generador vive en")
w("> `scripts/gen-matriz-roles-permisos.py` y falla si el Excel cambia de forma.")
w("")
w("> La sección 3 (**Anomalías**) **no forma parte del Excel**: son observaciones derivadas de")
w("> analizarlo, y cada una necesita confirmación del cliente.")
w("")
w("---")
w("")
w("## 1. Cómo se lee")
w("")
w("La matriz define, para cada combinación **Área + Nivel** (la fila), a qué **sensibilidades de")
w("qué áreas** (la columna) ese nivel tiene acceso.")
w("")
w("- **P / R / C** = `Público interno` / `Restringido` / `Confidencial`.")
w("- Son **tres booleanos independientes, no una jerarquía**: `R` no implica `P`. Ver 3.1.")
w("- Cada área tiene 3 Niveles fijos, y la configuración de un Nivel es **independiente por área**:")
w("  el Nivel 1 de Tecnología no comparte nada con el Nivel 1 de Marketing.")
w("")

tot = len(order) * len(cols)
gr = sum(sum(v.values()) for v in data.values())

w("| Dimensión | Valor |")
w("|---|---|")
w(f"| Áreas | {len(areas)} |")
w("| Niveles por área | 3 (fijos) |")
w(f"| Combinaciones Área+Nivel | {len(order)} |")
w(f"| Celdas booleanas | {len(order)} {TIMES} {len(cols)} = **{tot}** |")
w(f"| Accesos otorgados (`True`) | **{gr}** ({gr / tot * 100:.1f}%) |")
w("")
w("---")
w("")
w("## 2. Matriz")
w("")

for a in areas:
    w(f"### {a}")
    w("")
    w("| Nivel | Área propia | Acceso a otras áreas |")
    w("|---|---|---|")
    for k in [k for k in order if k[0] == a]:
        cell = data[k]
        own = fmt(sens(cell, a))
        others = [f"{t} ({fmt(sens(cell, t))})" for t in areas if t != a and sens(cell, t)]
        w(f"| {k[1]} | {own} | {', '.join(others) if others else DASH} |")
    w("")

w("---")
w("")
w("## 3. Anomalías detectadas")
w("")
w("> Ninguna de estas anomalías es **ilegal** según el modelo: los casos de uso dicen")
w("> explícitamente que los checkboxes son libres y que **no hay validación cruzada**. Se listan")
w("> porque hay que confirmar que son intencionales y no errores de carga, y porque condicionan")
w("> cómo se implementa la resolución de permisos.")
w("")
w("### 3.1 `R` y/o `C` otorgados sin `P` " + DASH + " el patrón dominante")
w("")

no_p = [
    (k, a)
    for k in order
    for a in areas
    if (data[k][(a, "R")] or data[k][(a, "C")]) and not data[k][(a, "P")]
]

w(f"Ocurre en **{len(no_p)} celdas Área→Área**. No es un error aislado: es la forma habitual en")
w("que el Excel otorga acceso cruzado.")
w("")
w("**Consecuencia de implementación:** el resolvedor de permisos **no debe** derivar `P/R/C` por")
w("jerarquía ni rellenar hacia abajo. Si se implementa como jerarquía, estas celdas otorgan")
w("acceso a `Público interno` que el cliente no pidió.")
w("")
w("**A confirmar con el cliente:** ¿es deliberado que un nivel pueda leer `Restringido` de un")
w("área sin poder leer su `Público interno`?")
w("")
w("### 3.2 `C` otorgado sin `R` " + DASH + " no monótono dentro de la misma área")
w("")

anom = [(k, a) for k in order for a in areas if data[k][(a, "C")] and not data[k][(a, "R")]]

w(f"Ocurre en **{len(anom)} celdas** sobre {tot}:")
w("")
w("| Área + Nivel | Área destino | P | R | C |")
w("|---|---|---|---|---|")
for k, a in anom:
    c = data[k]
    w(
        f"| {k[0]} / {k[1]} | {a} | "
        + " | ".join(CHECK if c[(a, s)] else MID for s in "PRC")
        + " |"
    )
w("")
w("Estas son más llamativas que las de 3.1: dan acceso al material **más** sensible negando el")
w("intermedio. A diferencia de 3.1, no siguen un patrón, así que son las candidatas más")
w("probables a error de carga.")
w("")
w("### 3.3 Ruptura de monotonía entre Niveles de la misma área")
w("")

breaks = []
for a in areas:
    ks = [k for k in order if k[0] == a]
    S = {k[1]: {kk for kk, v in data[k].items() if v} for k in ks}
    n1, n2, n3 = S["Nivel 1"], S["Nivel 2"], S["Nivel 3"]
    if not n2 <= n1:
        breaks.append((a, "Nivel 2", "Nivel 1", sorted(n2 - n1)))
    if not n3 <= n2:
        breaks.append((a, "Nivel 3", "Nivel 2", sorted(n3 - n2)))

w(
    f"En {len(areas) - len({b[0] for b in breaks})} de las {len(areas)} áreas el acceso decrece con"
)
w(f"el número de nivel (`Nivel 1 {SUPSET} Nivel 2 {SUPSET} Nivel 3`).")
w(f"{len({b[0] for b in breaks})} áreas rompen esa regla:")
w("")
w("| Área | Ruptura | El nivel inferior tiene y el superior no |")
w("|---|---|---|")
for a, lo, hi, diff in breaks:
    d = ", ".join(f"{t} ({s})" for t, s in diff)
    w(f"| {a} | `{lo} {NSUBSET} {hi}` | {d} |")
w("")
w("**A confirmar:** si el número de Nivel representa jerarquía organizacional (1 = más alto),")
w("estas filas dicen que un cargo más bajo ve material que su superior no ve. Si el número es solo")
w("un identificador sin orden implícito, no hay nada que corregir " + DASH + " pero entonces la UI")
w("no debería presentarlos en un orden que sugiera jerarquía.")
w("")
w("### 3.4 Conteo de accesos por combinación")
w("")
w("Útil como control de regresión al cargar los defaults: si el seed no reproduce estos números,")
w("algo se perdió en la carga.")
w("")
w("| Área | Nivel 1 | Nivel 2 | Nivel 3 |")
w("|---|---|---|---|")
for a in areas:
    cnt = {k[1]: sum(data[k].values()) for k in order if k[0] == a}
    w(f"| {a} | {cnt['Nivel 1']} | {cnt['Nivel 2']} | {cnt['Nivel 3']} |")
w("")
w(f"Total: **{gr}** accesos otorgados sobre {tot} celdas posibles.")
w("")
w("---")
w("")
w("## 4. Lo que esta matriz NO define")
w("")
w("El Excel cubre únicamente el eje **acceso a carpetas por Área + Nivel**. Los casos de uso")
w("definen dos ejes más que **no tienen datos en este archivo** y necesitan default explícito:")
w("")
w("1. **Permisos de uso de plataforma** por Área + Nivel " + DASH + " crear proyectos, compartir")
w("   conversaciones, agregar/desactivar fuentes propias, marcar como \"no relevante\", ver consumo")
w("   (tokens/costo). Los casos de uso dicen que vienen \"con una configuración default")
w("   pre-cargada\", pero **esa configuración default no está en ningún documento provisto**.")
w("2. **Permisos de administración** del rol Admin " + DASH + " el default está definido en prosa")
w("   (todos `on`), pero la lista completa de permisos no: los casos de uso la dan como ejemplo")
w("   abierto (\"alta de áreas, vinculación de carpetas, gestión de usuarios, auditoría,")
w("   integraciones, etc.\"). Hay que cerrar la lista antes de implementar la pantalla.")
w("")
w("Además, el Excel usa 9 áreas concretas de Tekiio. Son **datos de seed, no schema**: las áreas")
w("se dan de alta por UI (UC-A1) y la matriz tiene que funcionar con cualquier cantidad.")

with open(OUT_MD, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(L) + "\n")

payload = {
    "source": "Roles y permisos por Area - RAG Tekiio.xlsx",
    "version": "1.0.0",
    "generated_by": "scripts/gen-matriz-roles-permisos.py",
    "semantics": {
        "sensitivities": {
            "P": "Publico interno",
            "R": "Restringido",
            "C": "Confidencial",
        },
        "hierarchical": False,
        "note": (
            "P/R/C are independent booleans, not a hierarchy. R does not imply P. "
            "Do not fill down when resolving permissions."
        ),
    },
    "areas": areas,
    "levels": ["Nivel 1", "Nivel 2", "Nivel 3"],
    "grants": [
        {
            "area": k[0],
            "level": k[1],
            "access": {t: {s: data[k][(t, s)] for s in "PRC"} for t in areas},
        }
        for k in order
    ],
    "totals": {"cells": tot, "granted": gr},
}

with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)
    f.write("\n")

print("OK md lines:", len(L))
print("OK json grants:", len(payload["grants"]))
print("anom 3.1 (R/C sin P):", len(no_p))
print("anom 3.2 (C sin R):", len(anom))
print("anom 3.3 (rupturas):", len(breaks))
