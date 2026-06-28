# Add-ons del cluster EKS — Fase C (B8)

Instala los 3 add-ons del cluster `mobeats-kb-dev` (K8s 1.34, us-east-1, cuenta 828876761290):

| Orden | Add-on | Chart | Versión | Para qué |
|------|--------|-------|---------|----------|
| 1 | aws-ebs-csi-driver | `aws-ebs-csi-driver/aws-ebs-csi-driver` | `2.62.0` | PVCs (StorageClass gp3) |
| 2 | AWS Load Balancer Controller | `eks/aws-load-balancer-controller` | `3.4.0` | crea el ALB desde el Ingress |
| 3 | External Secrets Operator | `external-secrets/external-secrets` | `2.7.0` | lee secrets de Secrets Manager |

> Versiones verificadas en runtime (index.yaml / GitHub releases / ArtifactHub). Antes de instalar,
> reconfirmá la última patch: `helm search repo <chart> --versions | head`.

---

## Prerequisitos

1. **Roles IRSA aplicados** (Fase C1 — `apply:dev`). Verificá que existen:
   ```bash
   terraform -chdir=infra/terraform output ebs_csi_role_arn alb_controller_role_arn iam_external_secrets_role_arn
   ```
   Los values de acá asumen los ARNs `arn:aws:iam::828876761290:role/mobeats-kb-dev-{ebs-csi,alb-controller,external-secrets}-irsa`.
2. **Tags de subnets** (P1) — ya aplicados (`infra/terraform/network-tags.tf`). El ALB Controller los necesita para autodescubrir subnets.
3. **Herramientas locales**: `helm`, `kubectl`, `aws` CLI + el **Session Manager plugin**.
4. **Acceso al API server privado** → ver la sección siguiente.

---

## Conectividad al API server PRIVADO (SSM port-forward)

> El endpoint del EKS es **privado** y el runner de CI vive en otra cuenta (no llega). Mientras se
> resuelve el acceso CI-driven (peering con Fede o runner en la VPC), los add-ons se instalan
> **manualmente** vía un túnel SSM a un nodo del cluster. Es el mismo enfoque del bootstrap.

### 0. Requisito: los nodos deben tener SSM habilitado
Verificá en **Systems Manager → Fleet Manager** que el nodo del EKS aparece como *managed node*.
Si **no** aparece, el node group no tiene `AmazonSSMManagedInstanceCore` → hay que agregarla en
terraform (`iam_role_additional_policies` del node group `app`) y reaplicar **antes** de seguir.

### 1. Levantar el túnel (terminal A — dejar abierta)
```bash
export CLUSTER=mobeats-kb-dev REGION=us-east-1
ENDPOINT=$(aws eks describe-cluster --name "$CLUSTER" --region "$REGION" \
  --query 'cluster.endpoint' --output text | sed 's|https://||')
NODE=$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:eks:cluster-name,Values=$CLUSTER" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
echo "endpoint=$ENDPOINT  node=$NODE"
aws ssm start-session --target "$NODE" --region "$REGION" \
  --document-name AWS-StartPortForwardingSessionToRemoteHost \
  --parameters "host=$ENDPOINT,portNumber=443,localPortNumber=6443"
```

### 2. Apuntar kubeconfig al túnel (terminal B)
El cert del API server es para su hostname real, no para `localhost` → usamos `--tls-server-name`
(NO `insecure-skip-tls-verify`).
```bash
export CLUSTER=mobeats-kb-dev REGION=us-east-1
ENDPOINT=$(aws eks describe-cluster --name "$CLUSTER" --region "$REGION" --query 'cluster.endpoint' --output text | sed 's|https://||')
aws eks update-kubeconfig --name "$CLUSTER" --region "$REGION"
CTX=$(kubectl config current-context)
CLUSTER_KEY=$(kubectl config view -o jsonpath="{.contexts[?(@.name=='$CTX')].context.cluster}")
kubectl config set-cluster "$CLUSTER_KEY" --server="https://localhost:6443" --tls-server-name="$ENDPOINT"
kubectl get nodes   # debe responder con el nodo del cluster
```
> Cuando termines, revertí: `kubectl config set-cluster "$CLUSTER_KEY" --server="https://$ENDPOINT"`
> y cerrá el túnel (Ctrl-C en terminal A).

---

## Instalación

### 1) aws-ebs-csi-driver
```bash
helm repo add aws-ebs-csi-driver https://kubernetes-sigs.github.io/aws-ebs-csi-driver && helm repo update
helm upgrade --install aws-ebs-csi-driver aws-ebs-csi-driver/aws-ebs-csi-driver \
  --namespace kube-system --version 2.62.0 \
  --values infra/addons/ebs-csi-values.yaml
# StorageClass gp3 default + desmarcar gp2:
kubectl apply -f infra/addons/storageclass-gp3-default.yaml
kubectl patch storageclass gp2 -p '{"metadata":{"annotations":{"storageclass.kubernetes.io/is-default-class":"false"}}}'
# verificar:
kubectl -n kube-system get pods -l app.kubernetes.io/name=aws-ebs-csi-driver
kubectl get sc   # gp3 = (default), gp2 sin marcador
```

### 2) AWS Load Balancer Controller
```bash
# CRDs PRIMERO (helm upgrade NO los instala) — una sola vez:
kubectl apply -k "github.com/aws/eks-charts/stable/aws-load-balancer-controller/crds?ref=master"
helm repo add eks https://aws.github.io/eks-charts && helm repo update eks
helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
  -n kube-system --version 3.4.0 \
  -f infra/addons/alb-controller-values.yaml
# verificar:
kubectl get deployment -n kube-system aws-load-balancer-controller   # READY 2/2
```

### 3) External Secrets Operator
```bash
helm repo add external-secrets https://charts.external-secrets.io && helm repo update external-secrets
helm upgrade --install external-secrets external-secrets/external-secrets \
  --namespace external-secrets --create-namespace --version 2.7.0 \
  -f infra/addons/external-secrets-values.yaml --wait
# verificar:
kubectl -n external-secrets get pods   # controller + webhook + cert-controller Running
kubectl get crd | grep external-secrets.io   # CRDs presentes
```

---

## Gotchas clave (del research verificado)

- **EBS CSI**: la annotation IRSA va **solo** en `ebs-csi-controller-sa`, NO en el node SA.
  `WaitForFirstConsumer` crea el EBS en la AZ del pod (un EBS no cruza AZ). No tener dos StorageClass default.
- **ALB Controller**: `serviceAccount.create=true` (el rol IRSA existe pero el SA no, y nada más lo crea).
  Los CRDs van **aparte** del `helm upgrade`. El controller gestiona su propio SG (no agregar annotations de SG).
  Descubre subnets por los tags `kubernetes.io/role/elb` + `internal-elb` (ya aplicados en P1).
- **External Secrets**: el `role-arn` va **solo** en el SA del controller. `--wait` evita que un
  `SecretStore` posterior (Fase D) falle con *"failed calling webhook"* antes de que el cert esté listo.

## Más adelante: cuando se resuelva el acceso CI-driven

Estos mismos charts/values se ejecutan igual desde un job de CI (`.gitlab/ci/addons.yml`) una vez que
el runner alcance el API server (peering con Fede o runner en la VPC). Solo cambia *quién* corre el `helm`.
Alternativa para el EBS CSI: instalarlo como **EKS managed add-on** (terraform `aws_eks_addon` +
`service_account_role_arn`), que corre server-side sin necesidad de llegar al API server.
