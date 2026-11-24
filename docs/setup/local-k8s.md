# Local Kubernetes Setup — Docker Desktop K8s + Lens

> This guide documents how to prepare the local Kubernetes environment for the Mobeats Knowledge Platform.
> Following these steps should take under 15 minutes on a fresh Windows 11 machine with Docker Desktop installed.
>
> **See ADR-015** (`docs/adr/ADR-015-local-k8s-docker-desktop-lens.md`) for the rationale behind Docker Desktop K8s over `docker-compose`, `kind`, or `minikube`.

---

## 1. Activate Kubernetes in Docker Desktop

1. Open **Docker Desktop** → click the gear icon (**Settings**).
2. Navigate to **Kubernetes** in the left sidebar.
3. Check **Enable Kubernetes**.
4. Click **Apply & Restart** and wait for Docker Desktop to restart (may take 2–5 minutes on first enable).
5. When done, the Docker Desktop tray icon shows a green Kubernetes indicator.

> **Note:** Kubernetes must be enabled separately from Docker Engine. Enabling Docker does NOT automatically enable Kubernetes.

---

## 2. Verify kubectl Context

After Docker Desktop restarts with Kubernetes enabled, verify that `kubectl` points to the local cluster:

```bash
kubectl config current-context
# Expected output: docker-desktop

kubectl cluster-info
# Expected: Kubernetes control plane is running at https://127.0.0.1:...
```

If the context is not `docker-desktop`, switch to it explicitly:

```bash
kubectl config use-context docker-desktop
```

Or use the task runner shortcut (once `Taskfile.yml` is in place):

```bash
task context
```

This runs `kubectl config use-context docker-desktop && kubectl get namespaces`.

---

## 3. Install Lens (Cluster IDE)

**Lens** is the recommended IDE for observing the local cluster (pods, logs, resources, events) without memorizing `kubectl` flags.

1. Download Lens from [https://k8slens.dev/](https://k8slens.dev/) and install it.
2. On first launch, Lens automatically reads `~/.kube/config` and discovers all contexts — including `docker-desktop`.
3. In the Lens sidebar, click **Catalog** → find the `docker-desktop` context → click **Connect**.
4. After connecting, navigate to **Workloads → Pods** and select the `mobeats-kb-local` namespace to see the deployed workloads.

> **Tip:** Once `task up` has run (B0), you will see the `mobeats-kb-local` namespace with API/worker/RAG pods. Lens provides real-time log streaming, resource graphs, and event history — useful for debugging B1+ deploys.

---

## 4. Create Namespaces

The Mobeats platform uses two namespaces in local development:

| Namespace | Contents |
|-----------|----------|
| `mobeats-kb-local` | App workloads + in-cluster data services (CloudNativePG, OpenSearch, Redis, MinIO) |
| `mobeats-kb-infra` | Optional platform add-ons (ingress-nginx). **Not** the CNPG operator: the umbrella chart installs CloudNativePG as a subchart in the release namespace `mobeats-kb-local` |

### Option A — Apply the manifest (recommended, idempotent)

```bash
kubectl apply -f infra/k8s/namespace.yaml
```

This can be run multiple times safely — `kubectl apply` is idempotent (no error if namespace already exists).

### Option B — One-liner commands

```bash
kubectl create namespace mobeats-kb-local --dry-run=client -o yaml | kubectl apply -f -
kubectl create namespace mobeats-kb-infra --dry-run=client -o yaml | kubectl apply -f -
```

Verify:

```bash
kubectl get namespaces | grep mobeats-kb
# Expected:
# mobeats-kb-infra     Active   ...
# mobeats-kb-local     Active   ...
```

---

## 5. Install ingress-nginx

`ingress-nginx` is the Ingress controller for routing HTTP traffic to services in the cluster. Install it in the `mobeats-kb-infra` namespace:

```bash
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm repo update

helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx \
  -n ingress-nginx \
  --create-namespace
```

Verify the controller is running:

```bash
kubectl get pods -n ingress-nginx
# Expected: ingress-nginx-controller-... STATUS: Running
```

> **Local DNS:** To reach the API via `http://kb.local/health`, add an entry to your hosts file:
> - **Windows:** `C:\Windows\System32\drivers\etc\hosts` → `127.0.0.1 kb.local`
> - **macOS/Linux:** `/etc/hosts` → `127.0.0.1 kb.local`

---

## 6. Gotchas — PVC `hostpath` in Docker Desktop

Docker Desktop K8s uses the `hostpath` StorageClass by default. This provisioner has important limitations that cost B1 time if not known upfront:

### 6.1 Data lives in the Docker VM, not on the Windows/macOS host

PersistentVolumes created with `hostpath` are stored **inside the Docker Desktop VM filesystem** — NOT in your Windows home directory or any Windows path you can browse. This means:

- You **cannot** access the data from Windows Explorer.
- Tools that assume "host path = Windows path" (e.g., some backup scripts) will not find the data.

### 6.2 Data does NOT survive a Kubernetes cluster reset

If you click **Reset Kubernetes Cluster** in Docker Desktop settings (or reset the VM), **all PersistentVolume data is lost**. This includes PostgreSQL data, OpenSearch indexes, and MinIO buckets.

> In local development this is usually acceptable (data is test data), but be aware before running a cluster reset.

### 6.3 Only `ReadWriteOnce` is guaranteed

The `hostpath` provisioner supports `ReadWriteOnce` (RWO) only — a single node can mount the volume at a time. `ReadWriteMany` (RWX) is NOT guaranteed.

Since Docker Desktop K8s is single-node, this is not a practical problem. But chart templates must not hard-code `ReadWriteMany` access mode for local.

### 6.4 StorageClass verification

To check what StorageClasses are available in your local cluster:

```bash
kubectl get storageclass
# Expected output for Docker Desktop:
# NAME                 PROVISIONER          RECLAIMPOLICY   VOLUMEBINDINGMODE   ALLOWVOLUMEEXPANSION   AGE
# hostpath (default)   docker.io/hostpath   Delete          Immediate           false                  ...
```

No additional storage provisioner needs to be installed for local dev — Docker Desktop provides `hostpath` automatically.

### 6.5 Summary for chart authors

When writing chart templates or values for local:
- Use `storageClass: "hostpath"` (or leave empty to use the default) in `values-local.yaml`.
- Use `storageClass: "gp3"` or the EBS CSI driver in `values-aws.yaml`.
- Never assume `ReadWriteMany` in local.
- The `mobeats-kb` chart already handles this per environment via the `values-*.yaml` swap pattern.

---

---

## Port-Forwards

After running `task up` (or `task up:minimal`), use these commands to reach each service from your local machine. Each command forwards the in-cluster Service to `localhost` on the conventional port.

> All port-forward commands run in the foreground. Press `Ctrl+C` to stop. Use separate terminal tabs for each service you want to access simultaneously.

| Service | Command | Local Access |
|---------|---------|-------------|
| PostgreSQL (read-write) | `kubectl port-forward svc/mobeats-kb-postgres-rw 5432:5432 -n mobeats-kb-local` | `psql postgresql://mobeats_kb:<pass>@localhost:5432/mobeats_kb` |
| Valkey (Redis protocol) | `kubectl port-forward svc/mobeats-kb-valkey 6379:6379 -n mobeats-kb-local` | `redis-cli -p 6379 -a <pass> PING` |
| OpenSearch | `kubectl port-forward svc/opensearch-cluster-master 9200:9200 -n mobeats-kb-local` | `curl http://localhost:9200/_cluster/health` |
| MinIO S3 API | `kubectl port-forward svc/mobeats-kb-minio 9000:9000 -n mobeats-kb-local` | S3-compatible endpoint `http://localhost:9000` |
| MinIO Console (UI) | `kubectl port-forward svc/mobeats-kb-minio-console 9001:9001 -n mobeats-kb-local` (separate Service; `svc/mobeats-kb-minio` exposes 9000 only) | Browser: `http://localhost:9001` |
| Keycloak (OIDC, local IdP) | `kubectl port-forward svc/mobeats-kb-keycloak 8080:8080 -n mobeats-kb-local` | `http://localhost:8080` (admin console + realm `mobeats`) |
| Ollama (embeddings) | `kubectl port-forward svc/mobeats-kb-ollama 11434:11434 -n mobeats-kb-local` | `http://localhost:11434` |

### Taskfile shortcuts

The `Taskfile.yml` provides convenience tasks for the most-used port-forwards:

```bash
task pf:postgres      # forwards Postgres rw → localhost:5432
task pf:valkey        # forwards Valkey → localhost:6379
task pf:opensearch    # forwards OpenSearch → localhost:9200
task pf:minio         # forwards MinIO S3 API → localhost:9000 (API only; console: see table above)
task pf:keycloak      # forwards Keycloak → localhost:8080
task pf:ollama        # forwards Ollama → localhost:11434
```

---

## Dev Credentials

Extract dev credentials from Kubernetes Secrets for use with desktop tools (DBeaver, RedisInsight, MinIO Console, etc.).

> These are **throwaway dev-only credentials** stored in Kubernetes Secrets. They must never be used in production. See `values-local.yaml` section `secrets:` for the plaintext source.

```bash
# PostgreSQL — username and password
kubectl get secret mobeats-kb-postgres-secret -n mobeats-kb-local \
  -o jsonpath='{.data.username}' | base64 -d && echo
kubectl get secret mobeats-kb-postgres-secret -n mobeats-kb-local \
  -o jsonpath='{.data.password}' | base64 -d && echo

# Valkey — redis-password
kubectl get secret mobeats-kb-valkey-secret -n mobeats-kb-local \
  -o jsonpath='{.data.redis-password}' | base64 -d && echo

# MinIO — root user and password (use for Console login or mc alias)
kubectl get secret mobeats-kb-minio-secret -n mobeats-kb-local \
  -o jsonpath='{.data.rootUser}' | base64 -d && echo
kubectl get secret mobeats-kb-minio-secret -n mobeats-kb-local \
  -o jsonpath='{.data.rootPassword}' | base64 -d && echo

# OpenSearch — admin credentials (security plugin disabled in local — no auth needed)
kubectl get secret mobeats-kb-opensearch-secret -n mobeats-kb-local \
  -o jsonpath='{.data.username}' | base64 -d && echo
```

### Connecting with desktop tools

| Tool | Service | Connection details |
|------|---------|-------------------|
| DBeaver / DataGrip | PostgreSQL | Host: `localhost:5432`, DB: `mobeats_kb`, user/pass from Secret above |
| RedisInsight | Valkey | Host: `localhost:6379`, password from `redis-password` key |
| MinIO Console | MinIO | `http://localhost:9001`, credentials from `rootUser`/`rootPassword` |
| curl / Postman | OpenSearch | `http://localhost:9200` (no auth — security disabled in local) |

---

## Visualización en Lens

[Lens](https://k8slens.dev/) provides a real-time view of the cluster resources without memorizing `kubectl` flags.

1. **Add the cluster:** Open Lens → **Catalog** → find the `docker-desktop` context → click **Connect**. Lens reads `~/.kube/config` automatically — no manual configuration needed.

2. **Navigate to the namespace:** In Lens, go to **Workloads → Pods** and select the `mobeats-kb-local` namespace from the namespace dropdown. You will see the pods for all 4 data services (Postgres, Valkey, OpenSearch, MinIO) plus the app workloads.

3. **View PersistentVolumeClaims:** Navigate to **Storage → Persistent Volume Claims** in the `mobeats-kb-local` namespace to see the `hostpath` PVCs created by each service. Remember: these PVCs are stored in the Docker Desktop VM — they do NOT survive **Reset Kubernetes Cluster**.

4. **CloudNativePG Cluster CRD:** The Postgres instance managed by CNPG is a custom resource. In Lens, navigate to **Custom Resources → clusters.postgresql.cnpg.io** to see the `mobeats-kb-postgres` Cluster resource and its status (should show `Cluster in healthy state`). The CNPG operator itself runs in the release namespace `mobeats-kb-local` (subchart of the umbrella chart).

5. **Real-time logs:** Click any pod → **Logs** tab for live log streaming. Particularly useful for monitoring the OpenSearch JVM startup (takes ~30-60 seconds) or debugging the CloudNativePG operator events.

---

## Reset limpio

> **Warning:** `helm uninstall` does NOT remove PersistentVolumeClaims or the CloudNativePG `Cluster` resource. These have `helm.sh/resource-policy: keep` set by their respective controllers. If you reinstall without cleaning up, the new deploy will attempt to mount existing PVCs (possibly with stale data) and the CNPG Cluster CR may conflict with the new install.

### Full cleanup procedure

Run these commands in order:

```bash
# Step 1 — uninstall the Helm release (removes most resources, but NOT PVCs or CNPG Cluster)
helm uninstall mobeats-kb -n mobeats-kb-local --ignore-not-found

# Step 2 — delete the CloudNativePG Cluster CR (the Postgres instance)
# The CNPG operator will then clean up the Postgres pods and associated resources
kubectl delete cluster mobeats-kb-postgres -n mobeats-kb-local --ignore-not-found

# Step 3 — delete all PersistentVolumeClaims in the namespace
# WARNING: this permanently deletes all data (Postgres, OpenSearch indexes, MinIO buckets, Valkey snapshots)
kubectl delete pvc --all -n mobeats-kb-local

# Step 4 — verify everything is gone before reinstalling
kubectl get pods,pvc,cluster -n mobeats-kb-local
# Expected: No resources found in mobeats-kb-local namespace.

# Step 5 — reinstall from scratch
task up:minimal  # or: task up
```

> **When to use this:** before switching between branches with incompatible schema changes, when PVCs have stale/corrupt data, or when debugging a failed deploy from scratch. For normal development, `task down && task up` is sufficient (but keeps PVCs).

---

## Quick reference

```bash
# Switch context and verify
kubectl config use-context docker-desktop
kubectl cluster-info

# Create namespaces (idempotent)
kubectl apply -f infra/k8s/namespace.yaml

# Install ingress-nginx
helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx -n ingress-nginx --create-namespace

# Deploy the app (full stack)
task up

# Deploy the app (RAM-restricted, Windows daily dev)
task up:minimal

# View logs (task logs takes no arguments: it tails every mobeats-kb pod)
task logs
kubectl logs deployment/mobeats-kb-api -n mobeats-kb-local --tail=100

# Teardown
task down
```
