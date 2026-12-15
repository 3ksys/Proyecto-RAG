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
| **Primera vez** (Docker limpio/reseteado) | `task demo:bootstrap` → luego `task demo:ingest` (sube `apps/backend/demo-docs`) |
| **Prendés la PC / arrancás Docker** | `task demo:resume` |
| **Cargar más documentos** | `task demo:ingest -- ./ruta/al/doc.pdf` |
| **Terminás de trabajar (liberar RAM)** | `task demo:down` |
| **Apagás la PC** | apagás Docker Desktop normalmente — los datos quedan |

Acceso: **http://localhost:3000** — login `analyst-local` / `analyst-local-dev`. Hoy el login de la
interfaz falla en local con `401 unauthorized_client`: ver T-10 en
[`docs/planning/pendientes.md`](../planning/pendientes.md).

---

## 2. Levantar

### `task demo:bootstrap` — instalación FRESCA (una sola vez)
Docker limpio, tras un "Reset Kubernetes Cluster" o sobre una instalación existente (es
re-ejecutable). Hace todo de un saque: build de `api:local` y `frontend:local` → repos de Helm →
deploy two-phase (webhook race de CNPG; la fase 1 se saltea si Postgres ya existe) → migraciones →
siembra del tenant, de la matriz de accesos (Áreas, Niveles y carpetas clasificadas) y del Admin
`analyst-local@mobeats.test` → password de `mobeats_app` alineada con el chart → app-pods →
port-forwards. **Deja la web andando, pero SIN documentos.** Necesita `apps/backend/.env` (si falta,
lo copia de `.env.example`).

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
task demo:ingest                                   # sube apps/backend/demo-docs/* (documentos ficticios)
task demo:ingest -- ./ruta/manual.pdf ./ruta/*.docx
task demo:ingest -- -CollectionId <uuid> ./doc.md  # colección explícita
```

Formatos: los que devuelve `GET /collections/{id}/sources/formats` (hoy `.pdf .docx .txt .md .json
.csv .xlsx .xls .xlt .pptx`, tope global 25 MiB). El script (`seed_source.py`) usa la misma API que la
subida de la UI, `POST /collections/{id}/sources/upload`: la API guarda el archivo en MinIO, crea la
fuente y encola el job, así que **el worker queda prendido** y no hace falta port-forward a MinIO.
Sin `-CollectionId` usa la primera colección visible ordenada por nombre y la imprime. Re-subir un
documento con el mismo nombre no falla: se informa y se omite.

> **Tiempos (embedding en CPU, un documento a la vez):** segundos los `.txt`/`.md`; varios minutos
> un `.pdf`/`.docx` grande. Progreso:
> `kubectl logs deployment/mobeats-kb-worker -n mobeats-kb-local -f`.

> **Para responder preguntas** el api necesita el LLM: en el cluster local es Vertex Gemini y requiere
> el Secret `mobeats-kb-gcp-secret` (ver el `README.md` raíz). Sin él la ingesta y la búsqueda
> funcionan, pero la generación de la respuesta falla.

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
| `mobeats-kb-postgres-1` | chunks + embeddings (pgvector) + metadatos (sources, orgs, collections, users) |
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

- **`/query` da 500 / "Error de conexión"** → ¿`mobeats_app` con la password del chart
  (`mobeats_app_local`)? ¿existe el Secret `mobeats-kb-gcp-secret`? Corré `task demo:resume`
  (re-alinea la password) o revisá
  `kubectl logs deployment/mobeats-kb-api -n mobeats-kb-local`.
- **Login entra pero queda cargando** → port-forwards caídos: `task pathb:pf`.
- **Tras prender Docker, nada responde** → `task demo:resume`.
- Ver más detalle de auth/CORS/OTel en [local-k8s-demo-frontend.md](local-k8s-demo-frontend.md).
