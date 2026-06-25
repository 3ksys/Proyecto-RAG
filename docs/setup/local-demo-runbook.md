# Runbook — Demo local del RAG (prender / apagar / ingestar sin perder datos)

Guía operativa de la demo local en **Docker Desktop Kubernetes** (namespace `mobeats-kb-local`).
Cubre el ciclo completo: levantar, ingestar documentos, consultar, apagar — **garantizando que la
información ingestada no se pierde** entre apagados.

> **Regla de oro:** los datos viven en PVCs `hostpath` (en la VM de Docker Desktop). Sobreviven a
> apagar/prender Docker y a `helm uninstall` (gracias a `resource-policy: keep`). **Solo** los borra
> el "Reset Kubernetes Cluster" de Docker Desktop o borrar los PVCs/cluster a mano.

---

## 1. El ciclo de cada día (TL;DR)

| Momento | Comando |
|---|---|
| **Primera vez** (Docker limpio/reseteado) | `task demo:bootstrap` → luego `task demo:ingest -- ./apps/backend/sample-docs/*` |
| **Prendés la PC / arrancás Docker** | `task demo:resume` |
| **Cargar más documentos** | `task demo:ingest -- ./ruta/al/doc.pdf` |
| **Terminás de trabajar (liberar RAM)** | `task demo:down` |
| **Apagás la PC** | apagás Docker Desktop normalmente — los datos quedan |

Acceso: **http://localhost:3000** — login `analyst-local` / `analyst-local-dev`.

---

## 2. Levantar

### `task demo:bootstrap` — instalación FRESCA (una sola vez)
Docker limpio o tras un "Reset Kubernetes Cluster". Hace todo de un saque: build del frontend
(localhost) → deploy two-phase (webhook race de CNPG) → migraciones + seed → sync password de
`mobeats_app` → escala app-pods → port-forwards. **Deja la web andando, pero SIN documentos.**

### `task demo:resume` — re-levantar tras prender Docker
Al prender Docker Desktop, los pods vuelven solos y los datos persisten, **pero mueren los
port-forwards**. Este comando: espera Postgres Ready → re-sync password (idempotente) → escala
app-pods a 1 → re-levanta los port-forwards. **NO re-ingesta** (los docs ya están en los PVCs).

### `task demo:up` — re-deploy día a día (sin reset)
Re-buildea el frontend y reconcilia el chart sin tocar el Postgres. Útil tras cambiar el chart o
el código del frontend. Repetible sin romper la DB.

---

## 3. Ingestar documentos — `task demo:ingest`

```bash
task demo:ingest -- ./apps/backend/sample-docs/*.docx ./apps/backend/sample-docs/*.pdf
```

Tipos soportados: `.txt .md .pdf .docx`. El script ejecuta el flujo de 2 fases que el RAG exige:

1. **worker OFF** (`replicas=0`) — *chicken-and-egg*: el `source_id` se conoce recién tras el `POST
   /sources`, pero el job se encola al instante; si el worker corre, agarra el job antes de que el
   archivo esté en MinIO → `StorageError` → fuente `failed`.
2. **alta + upload** (`seed_source.py`) — crea la fuente (`status=queued`, encola en Valkey) y sube
   el raw a MinIO. Las credenciales de MinIO se leen del secret del cluster (no del `.env`).
3. **worker ON** (`replicas=1`) — procesa la cola: parse → chunk → embed (bge-m3) → index
   (OpenSearch + pgvector). **Crea el índice `mobeats-kb-chunks`** si no existe.
4. **sync password** de `mobeats_app` (idempotente).

> **Tiempos (embedding en CPU, secuencial `max_jobs=1`):** ~5-9 min por `.docx`/`.pdf` grande;
> <15s los `.txt`/`.md`. Seguí el progreso:
> `kubectl logs deployment/mobeats-kb-worker -n mobeats-kb-local -f` (un `← ... ingest_source` por doc).

> **Importante:** un proyecto **sin documentos** hace que `/query` devuelva 500 (el índice de
> OpenSearch no existe hasta el primer doc). Siempre ingestá al menos uno antes de demostrar.

---

## 4. Apagar

| Comando / acción | Qué baja | Datos |
|---|---|---|
| `task demo:down` | app-pods → 0 + port-forwards. Data-services siguen corriendo. | ✅ intactos |
| **Apagar Docker Desktop** | Todo el cluster se detiene. | ✅ intactos (PVCs en la VM) |
| `task down` (`helm uninstall`) | Borra el release de Helm. | ✅ intactos — PVCs con `resource-policy: keep` |
| **Reset Kubernetes Cluster** (Docker Desktop) | Borra la VM entera. | ❌ **SE PIERDEN** |

---

## 5. Persistencia — qué guarda los datos

Los documentos ingestados viven en **3 PVCs** (todos `hostpath`, todos anotados con
`helm.sh/resource-policy: keep`):

| PVC | Qué guarda |
|---|---|
| `mobeats-kb-postgres-1` | chunks + embeddings (pgvector) + metadatos (sources, orgs, projects) |
| `opensearch-cluster-master-...-0` | índice léxico `mobeats-kb-chunks` (BM25) |
| `mobeats-kb-minio` | objetos raw (los archivos originales subidos) |
| `mobeats-kb-ollama-models` | modelos descargados (bge-m3 ~1.2 GB) — evita re-descargar |

El blindaje quedó en el chart (`templates/ollama-pvc.yaml`, `templates/postgres-cluster.yaml`,
`values-local.yaml` → `minio.persistence.annotations` y `opensearch.persistence.annotations`) y
también aplicado a los PVCs ya existentes vía `kubectl annotate`.

> **Caveat OpenSearch:** sus PVCs nacen de `volumeClaimTemplates` (StatefulSet), que es **inmutable**.
> El cambio en `values` solo aplica a instalaciones **nuevas**; para un PVC ya creado se anota a mano:
> `kubectl annotate pvc <pvc> helm.sh/resource-policy=keep --overwrite -n mobeats-kb-local`.

---

## 6. Reset real (borrar datos A PROPÓSITO)

Como los PVCs tienen `keep`, un `helm uninstall` NO los borra y el Cluster CR de Postgres queda
huérfano del release. Para empezar de cero de verdad:

```bash
task down                                                          # uninstall del release
kubectl delete cluster mobeats-kb-postgres -n mobeats-kb-local     # borra el Cluster CNPG (a mano)
kubectl delete pvc --all -n mobeats-kb-local                       # borra TODOS los PVCs (datos)
# luego: task demo:bootstrap + task demo:ingest
```

(O, más simple: "Reset Kubernetes Cluster" en Docker Desktop borra todo de un saque.)

---

## 7. Troubleshooting rápido

- **`/query` da 500 / "Error de conexión"** → ¿hay documentos ingestados? ¿`mobeats_app` con la
  password correcta? Corré `task demo:resume` (re-sincroniza la password) o revisá
  `kubectl logs deployment/mobeats-kb-api -n mobeats-kb-local`.
- **Login entra pero queda cargando** → port-forwards caídos: `task pathb:pf`.
- **Tras prender Docker, nada responde** → `task demo:resume`.
- Ver más detalle de auth/CORS/OTel en [local-k8s-demo-frontend.md](local-k8s-demo-frontend.md).
