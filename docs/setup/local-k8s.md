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
| `mobeats-kb-infra` | Platform operators (CloudNativePG operator, ingress-nginx) |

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

# View logs
task logs -- api

# Teardown
task down
```
