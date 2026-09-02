# B8 — Diseño de red (dev) · Requisitos para el equipo de Infraestructura

| Campo | Valor |
|-------|-------|
| Proyecto | Mobeats Knowledge Base |
| Bloque | **B8 — AWS / producción** (entorno: **dev**) |
| Fecha | 2026-06-22 · **nota de revisión 2026-09-02**: el IdP dejó de ser Cognito y pasó a **Google Workspace**, lo que cambia un requisito de red (ver §3.3 y §4). El resto del diseño no se re-revisó. |
| Estado | **Propuesta / Draft** — para revisión del equipo de Infra |
| Premisa | La **VPC + subnets** y el **state backend de Terraform** (bucket S3 compartido con **lock nativo `use_lockfile`**, sin DynamoDB — según la convención de Tekiio) son **recursos compartidos**: los aprovisiona el equipo de Infra, **no** el Terraform de la aplicación. Este documento describe **qué necesita** la solución de esa red compartida. Ver [ADR-037](../adr/ADR-037-iac-terraform-stack-strategy.md) para la estrategia de organización del Terraform. |

---

## 1. Propósito

Definir el diseño de red mínimo que requiere el stack de Mobeats Knowledge Base
para desplegarse en AWS (dev), y enumerar los **requisitos concretos** que la
VPC compartida debe cumplir para que el Terraform de la aplicación pueda montar
EKS + servicios gestionados (RDS, ElastiCache, OpenSearch, S3) y exponerse vía ALB.

La aplicación **consume** la red por `data` sources de Terraform (lookup por IDs);
no crea ni VPC, ni subnets, ni NAT, ni el state backend.

---

## 2. Diseño propuesto (dev)

**1 VPC · 2 Availability Zones · 6 subnets** (3 capas × 2 AZ).

```mermaid
graph TB
    subgraph VPC["VPC compartida (consumida via data source)"]
        direction TB
        subgraph AZa["Availability Zone A"]
            pubA["Subnet pública-a<br/>ALB · NAT Gateway"]
            appA["Subnet privada-app-a<br/>EKS nodes: api / worker / frontend + Ollama"]
            dataA["Subnet privada-data-a<br/>RDS · ElastiCache · OpenSearch"]
        end
        subgraph AZb["Availability Zone B"]
            pubB["Subnet pública-b<br/>ALB"]
            appB["Subnet privada-app-b<br/>EKS nodes + Ollama"]
            dataB["Subnet privada-data-b<br/>RDS (standby) · ElastiCache · OpenSearch"]
        end
    end

    classDef pub fill:#fff3cd,stroke:#ffc107,color:#000
    classDef app fill:#cfe2ff,stroke:#0d6efd,color:#000
    classDef data fill:#d4edda,stroke:#28a745,color:#000
    class pubA,pubB pub
    class appA,appB app
    class dataA,dataB data
```

### 2.1 Capas de subnets

| Capa | Subnets | AZ | Qué aloja | Ruta a internet |
|------|---------|----|-----------|-----------------|
| **Pública** | 2 (1 por AZ) | a, b | ALB (ingress), NAT Gateway | IGW (entrante/saliente) |
| **Privada-app** | 2 (1 por AZ) | a, b | EKS worker nodes (api/worker/frontend + Ollama embeddings) | Solo saliente vía NAT |
| **Privada-data** | 2 (1 por AZ) | a, b | RDS PostgreSQL, ElastiCache (Valkey), OpenSearch | **Sin ruta a internet** |

### 2.2 Fundamento del dimensionamiento

- **2 Availability Zones** — no es preferencia, es **piso técnico**:
  - RDS exige un **DB Subnet Group con subnets en ≥2 AZ** (aun para instancia single-AZ).
  - ElastiCache y OpenSearch requieren subnet groups multi-AZ para alta disponibilidad.
  - El **control plane de EKS** necesita subnets en ≥2 AZ para sus ENIs.
  - Para dev, 2 AZ es el balance costo/resiliencia. **Producción → 3 AZ.**
- **3 capas de subnets** — separan los tres tipos de tráfico (internet entrante / cómputo / datos).
  Los datos (RDS/cache/search) quedan **sin ruta a internet**: solo accesibles desde la
  capa de cómputo por Security Group. Es la separación que exige cualquier revisión de seguridad.
- **Alternativa mínima** (si Infra prefiere simplificar dev): **4 subnets** (2 públicas +
  2 privadas), juntando app+data en una sola capa privada y separando por Security Groups.
  Funciona, pero se pierde el aislamiento físico de la capa de datos.

---

## 3. Requisitos para la VPC compartida (acción del equipo de Infra)

Para que el stack de la aplicación se despliegue correctamente, la VPC y sus subnets
deben cumplir lo siguiente. **Estos son los puntos accionables.**

### 3.1 Tags de Kubernetes en las subnets — **CRÍTICO**

Sin estos tags, el **AWS Load Balancer Controller** no puede crear el ALB y el
autodiscovery de subnets de EKS falla:

| Subnets | Tag | Valor |
|---------|-----|-------|
| Públicas | `kubernetes.io/role/elb` | `1` |
| Privadas | `kubernetes.io/role/internal-elb` | `1` |
| Todas (las que use el cluster) | `kubernetes.io/cluster/<cluster-name>` | `shared` |

> `<cluster-name>` propuesto: `mobeats-kb-dev`.

### 3.2 Espacio de direcciones (CIDR / IPs)

El **VPC CNI de EKS asigna una IP de la subnet a cada Pod**. Las subnets de la capa
**privada-app** deben tener espacio suficiente para nodos + pods + ENIs.

- Sugerencia: subnets privada-app de `/22`–`/20` (≈1024–4096 IPs por subnet) según
  densidad de pods esperada. Las capas pública y privada-data pueden ser más chicas (`/24`).
- El CIDR de la VPC **no debe solaparse** con otras VPC (peering presente o futuro).

### 3.3 Salida a internet (NAT) y rutas

- Las subnets **privada-app** necesitan **salida vía NAT Gateway** (pull de imágenes desde
  ECR, llamadas a la API de Bedrock si no se usa VPC endpoint).
- ⚠️ **Requisito nuevo desde el cambio de IdP (2026-09-02): el pod del `api` necesita salida a
  internet hacia Google**, y esto **NO se puede cubrir con un VPC endpoint**. Cuando el IdP era
  Cognito, era un servicio regional de AWS y un interface endpoint alcanzaba; Google Workspace es
  internet público. Concretamente el `api` llama a `accounts.google.com` (canje del authorization
  code, el único lugar donde se usa el client secret) y a `www.googleapis.com` (JWKS para validar
  la firma del ID token). **Sin esa salida, el login no funciona en absoluto** — no degrada, falla.
- Las subnets **públicas** enrutan a un **Internet Gateway**.
- **A confirmar con Infra:** ¿el NAT Gateway lo provee la VPC compartida, o lo crea el
  Terraform de la aplicación en las subnets públicas?

### 3.4 VPC Endpoints (alternativa/complemento al NAT)

Para reducir tráfico por NAT y/o cumplir requisitos de seguridad, conviene disponer de
endpoints hacia los servicios regionales que el stack consume:

| Servicio | Tipo de endpoint | Uso |
|----------|------------------|-----|
| S3 | Gateway (sin costo) | almacenamiento de documentos (raw) |
| ECR (`api` + `dkr`) | Interface | pull de imágenes de los pods |
| Secrets Manager | Interface | secretos vía External Secrets Operator |
| **Bedrock runtime** | Interface | LLM de chat (Claude en Bedrock) |
| STS | Interface | IRSA (IAM Roles for Service Accounts) |
| CloudWatch Logs | Interface | logs |

> **A confirmar con Infra:** ¿estos endpoints ya existen en la VPC compartida, o entran
> en el Terraform de la aplicación?

### 3.5 DNS

- La VPC debe tener **`enableDnsSupport` y `enableDnsHostnames` activados**
  (requisito de EKS con nodos privados y de los interface endpoints).

---

## 4. Mapa de servicios → red (referencia)

Justifica por qué el diseño separa las capas: no todos los servicios viven dentro de la VPC.

| Servicio | ¿En la VPC? | Capa de subnet | Requisito de red |
|----------|-------------|----------------|------------------|
| EKS (control plane) | Sí (ENIs) | privadas | ≥2 AZ |
| EKS nodes (app-pods + Ollama CPU) | Sí | privada-app | muchas IPs (1/pod), salida NAT |
| RDS PostgreSQL (+pgvector) | Sí | privada-data | DB Subnet Group ≥2 AZ |
| ElastiCache (Valkey) | Sí | privada-data | subnet group ≥2 AZ |
| OpenSearch Service | Sí | privada-data | subnets según zone-awareness |
| ALB (ingress) | Sí | pública | ≥2 públicas en ≥2 AZ |
| NAT Gateway | Sí | pública | salida de las privadas |
| S3 / Bedrock / Secrets Manager / ECR / CloudWatch | **No** (regionales de AWS) | — | VPC endpoint o NAT |
| **Google Workspace** (`accounts.google.com`, `www.googleapis.com`) — el IdP | **No** (internet público) | — | ⚠️ **Sólo NAT.** No existe VPC endpoint para un servicio que no es de AWS |
| ~~Cognito~~ | — | — | Retirado del path de auth; ver la nota de revisión del encabezado |

---

## 5. Decisiones a confirmar con Infra

1. **Capas de subnets:** ¿3 capas (6 subnets, con aislamiento de datos) o el mínimo de
   2 capas (4 subnets)? — *Recomendación de la app: 3 capas.*
2. **NAT Gateway:** ¿provisto por la VPC compartida o creado por el Terraform de la app?
3. **VPC Endpoints (§3.4):** ¿existentes en la VPC compartida o a cargo de la app?
4. **CIDR de las subnets privada-app (§3.2):** confirmar tamaño según densidad de pods.
5. **Tags de Kubernetes (§3.1):** ¿los aplica Infra sobre las subnets compartidas, o se
   nos otorga permiso para taggearlas desde el Terraform de la app?

---

> **Nota:** producción usará el mismo diseño escalado a **3 AZ**. El swap local↔AWS de la
> aplicación se resuelve por *values* de Helm (`values-aws.yaml`), no por cambios de red.
