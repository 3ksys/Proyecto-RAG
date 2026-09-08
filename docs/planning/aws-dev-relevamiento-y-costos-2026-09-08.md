# Relevamiento AWS — ambiente `dev` del KB, con costos reales

| Campo | Valor |
|---|---|
| Fecha | **2026-09-08** |
| Cuenta | `828876761290` |
| Región | `us-east-1` |
| Período facturado | **agosto 2026** (mes completo y estable) |
| Fuente de costos | AWS Cost Explorer, agrupado por servicio |
| Fuente de infraestructura | `infra/terraform/` (sin `.terraform/`), `charts/mobeats-kb/values-dev.yaml`, y consola AWS |
| Reemplaza a | `aws-cost-estimate-prod.md` v2.0.0 (2026-07-01), retirado en el mismo commit |

> **Qué es este documento y qué no.** Es un **relevamiento del ambiente que existe hoy**, con la
> factura real al lado. **No es una cotización de producción** — esa vive en [`aws-estimacion-prod-2026-09-08.md`](aws-estimacion-prod-2026-09-08.md) y se construye
> a partir de acá, pero requiere decisiones que todavía no están tomadas —cantidad de usuarios,
> SLA, si prod tiene su propio cluster— y sobre todo requiere resolver el hallazgo nº 1.

---

## 1. Los tres hallazgos que importan antes que cualquier número

### 1.1 El IaC no sabe construir el prod que se venía cotizando

De los tres servicios de datos, **solo RDS tiene el Multi-AZ parametrizado por entorno**. Los otros
dos lo tienen **hardcodeado en `false`**, sin variable y sin depender de `environment`:

| Servicio | Multi-AZ en prod | Evidencia |
|---|---|---|
| RDS | ✅ automático | `modules/data/rds.tf:35` → `multi_az = local.multi_az`, con `main.tf:15` → `= local.is_prod` |
| **OpenSearch** | ❌ **hardcodeado** | `modules/data/opensearch.tf:26-27` → `instance_count = 1`, `zone_awareness_enabled = false` |
| **ElastiCache** | ❌ **hardcodeado** | `modules/data/elasticache.tf:45-47` → `num_cache_clusters = 1`, `automatic_failover_enabled = false`, `multi_az_enabled = false` |

**Un `terraform apply` con `environment = "prod"` hoy levantaría un prod donde la base es Multi-AZ
pero el buscador y la cache son de un solo nodo sin failover.** En silencio, sin error ni warning.

Lo agrava que **el mecanismo existe y está en el mismo módulo**: `local.is_prod` está definido y RDS
lo usa. Los otros dos simplemente no lo consultan. Y hay un `check "subnets_multi_az"`
(`modules/data/main.tf:28`) que valida que las subredes crucen AZs — o sea que el módulo verifica la
precondición de una alta disponibilidad que después dos de sus tres servicios no construyen.

**Es un bloqueo para cotizar prod**, no un detalle: la diferencia entre lo que el código produce y
lo que una cotización Multi-AZ asume son **~$525/mes**, y el problema real no es la plata sino que
el ambiente no tendría la disponibilidad prometida.

### 1.2 La VPC de producción ya existe y ya factura

`tekiio-prod-vpc` (`vpc-0d505bbc164657166`, CIDR `10.2.0.0/16`) está **construida y corriendo**: 4
subredes públicas/privadas en `us-east-1a` y `us-east-1b`, 3 tablas de ruteo, **su propio NAT
Gateway** (`nat-041c95c5ec5a7c527`) y 2 IPs públicas.

Eso significa que **parte del costo de la factura actual ya es infraestructura de producción**, no
de dev: **~$40/mes** que hasta ahora se estaban leyendo como costo del ambiente de desarrollo.

### 1.3 Este repo no crea red

No hay un solo `aws_vpc`, `aws_subnet`, `aws_nat_gateway` ni `aws_eip` en los 61 bloques de
Terraform. La VPC se consume **read-only** desde el state del stack `terraform-vpcs` de Tekiio
(`infra/terraform/remote-state.tf:11`), y el repo lo declara explícitamente:

> `network-tags.tf:16-17` — *"'shared' (NO 'owned'): la VPC es compartida con otras apps; el cluster
> NO es dueño de las subnets y NO debe poder disponer de ellas."*

Consecuencia práctica: **la red no es un costo del KB que se pueda escalar a prod**. Prod tendrá su
propia decisión de red, que se dimensiona de cero.

---

## 2. Inventario de infraestructura real

### 2.1 Lo que este repo declara y crea

| Componente | Recurso | Nombre real | Evidencia |
|---|---|---|---|
| Cluster | EKS v21.24.0, endpoint privado, logs `api/audit/authenticator` | `mobeats-kb-dev` | `modules/eks/main.tf:14,35` |
| Cómputo | 1 node group `app`, **`m7g.large` ARM**, desired 1 / max 3, On-Demand | NG `app` | `modules/eks/main.tf:52-67` |
| Base | RDS PostgreSQL 16, **`db.t4g.medium`**, gp3 20 GB (autoscale a 100), single-AZ | `mobeats-kb-dev-postgres` | `modules/data/rds.tf:8,13`; defaults en `variables.tf:41,52,57` |
| Búsqueda | OpenSearch, **1 nodo**, sin zone awareness, EBS gp3 20 GB | `mobeats-kb-dev` | `modules/data/opensearch.tf:20,26-27,33` |
| Cache/cola | ElastiCache Valkey, **1 nodo**, sin failover | `mobeats-kb-dev-valkey` | `modules/data/elasticache.tf:35,45-47` |
| Ingress | **1 solo ALB** — api y frontend comparten vía IngressGroup | `k8s-mobeatskbdev-253…` | `values-dev.yaml:264,289` (`group.name`) |
| Cifrado | **1 CMK**, creada por default del módulo EKS | key del cluster | `modules/eks/main.tf:7-8` |
| Secretos | 1 creado (`valkey`) + 3 consumidos + 1 gestionado por RDS | `mobeats-kb/dev/*` | `modules/data/elasticache.tf:80`; `main.tf:120,140,144` |
| Imágenes | 2 repos ECR, inmutables, scan on push, keep last 10 | `mobeats-kb-dev/{api,frontend}` | `main.tf:10-19` |
| Objetos | 1 bucket S3, versionado, SSE-S3 | `mobeats-kb-dev-raw` | `modules/data/s3.tf:8` |
| IA | Bedrock por IRSA — no hay recurso, solo permiso y consumo | inference profiles `us.anthropic.*` | `modules/iam/main.tf:81-85`; `values-dev.yaml:50,52` |
| DNS / TLS | Zona **consumida**, cert wildcard ACM (gratis) | `*.tekiio.mobeats.io` | `acm.tf:17,23` |
| **Deuda** | **Cognito**: user pool + domain + client + Lambda pre-token, **retirado como IdP** | `mobeats-kb-dev` | `main.tf:80`; `modules/cognito/main.tf:15,119,125` |

### 2.2 Lo que está explícitamente apagado

`values-dev.yaml:222-250` deshabilita **todas** las dependencias in-cluster, porque dev usa
servicios managed: CloudNativePG, OpenSearch in-cluster, MinIO, Redis, Valkey in-cluster,
**Ollama**, Keycloak, SigNoz, el colector OTel y `observability`. El node group de Ollama fue
eliminado del IaC (`modules/eks/main.tf:84-88`).

Workloads que sí corren: **api (1 réplica), worker (1 réplica) y frontend**.

### 2.3 Lo que comparte la cuenta y NO es del KB

| Recurso | Nombre | Dueño |
|---|---|---|
| Base | `tekiio-onboarding-dev-postgres`, `db.t4g.micro` | onboarding |
| Cómputo | ECS Fargate — **cero declaraciones de ECS en este repo** | onboarding |
| Ingress | `tekiio-onboarding-dev-alb` | onboarding |
| Logs | `/aws/ecs/containerinsights/tekiio-onboarding-dev/*`, `/ecs/tekiio-onboarding-dev/backend` | onboarding |
| Red | `tekiio-dev-vpc` completa | Tekiio, compartida |

---

## 3. Costos — agosto 2026

Total facturado en la cuenta: **US$ 376,63**. Julio fue **371,43**, casi idéntico: el run rate es
estable. Junio (**75,22**) fue parcial porque el deploy arrancó a mitad de mes — **cualquier cifra
derivada de junio no representa nada**.

### 3.1 Atribución por servicio

| Servicio | Total | **KB dev** | Onboarding | **Prod ya existente** | Base de la atribución |
|---|---:|---:|---:|---:|---|
| EKS | 68,45 | **68,45** | — | — | 685 h = 1 control plane a $0,10/h. El repo declara 1 |
| EC2-Instances | 55,92 | **55,92** | — | — | 685 h × `m7g.large` ($0,0816/h). **Las mismas 685 h que EKS** — no hay lugar para instancias de otra app |
| RDS | 59,68 | **49,75** | 9,93 | — | `t4g.medium` $47,45 + 20 GB gp3 $2,30. El resto es el `t4g.micro` de onboarding, **confirmado en consola** |
| EC2-Other | 63,63 | ~16 | ~16 | **~33** | Dominado por 2 NAT Gateway a ~$32,85 c/u: **uno de dev (compartido) y uno de prod** |
| ELB | 30,87 | **15,44** | 15,44 | — | 2 ALB, uno por app, **confirmado en consola** |
| OpenSearch | 26,91 | **26,91** | — | — | `t3.small.search` $26,28 + EBS ≈ $27,9. Match casi exacto con el single-node |
| CloudWatch | 26,69 | ~13 | ~13 | — | 4 log groups, 2 por app. **Split por conteo, no por volumen — ver §5** |
| VPC | 24,64 | ~7,30 | ~7,30 | **~7,30** | **6 IPs públicas × $3,65 = 21,90.** 4 en dev (`10.0.x`), **2 en prod** (`10.2.x`); el resto son IPs de los ALB |
| ElastiCache | 8,76 | **8,76** | — | — | `cache.t4g.micro` ≈ $9,34. Un nodo |
| ECS | 4,22 | — | **4,22** | — | **Cero declaraciones de ECS en `infra/` y `charts/`** |
| Secrets Manager | 3,87 | ~3 | ~0,9 | — | $0,40/secreto/mes |
| Bedrock (Cohere + Haiku) | 1,51 | **1,51** | — | — | Solo el KB tiene el permiso IRSA y los model IDs |
| KMS | 0,90 | **0,90** | — | — | $1/CMK. **Una sola** — RDS y OpenSearch usan claves AWS-managed (gratis) |
| Route 53 | 0,46 | ~0,23 | ~0,23 | — | 1 hosted zone, compartida |
| ECR | 0,10 | **0,10** | — | — | 2 repos con nombre propio |
| S3 | 0,02 | **0,02** | — | — | `mobeats-kb-dev-raw` |
| **Cognito** | **0,00** | 0,00 | — | — | Provisionado y sin uso. **Deuda de infra, no de costo** |
| resto | <0,01 | — | — | — | Lambda, SQS, CloudFront, SNS |

### 3.2 Resumen

| | US$/mes | % |
|---|---:|---:|
| **KB dev** | **~268** | 71% |
| Onboarding dev | ~67 | 18% |
| **Prod ya existente** (NAT + IPs) | **~40** | 11% |
| **Total** | **376,63** | |

---

## 4. Cómo se comporta cada línea del KB al ir a prod

**No se multiplica el total por un factor.** Cada línea responde a un driver distinto, y esa es la
única forma de que una estimación de prod signifique algo.

### Plano — cuesta lo mismo con 5 usuarios que con 50

| Línea | dev | Nota |
|---|---:|---|
| EKS control plane | 68,45 | $0,10/h fijo. **Trampa con fecha, detectada y resuelta el 2026-09-08.** El cluster corría **1.34**, cuyo soporte estándar terminaba el **1-dic-2026**: a partir de ahí pasaba a *extended support* a **$0,60/h — 6× el precio**, o sea de ~$73 a ~$438/mes. Se subió a **1.35** el mismo día, así que la línea sigue a $0,10/h. **Lo reutilizable no es la fecha, es la regla**: mantener la versión dentro del standard support es una línea del presupuesto, no higiene, y la fecha de corte de cada versión se consulta en EKS en vez de escribirse en un comentario — los del IaC razonaban sobre 1.33 con una fecha ya vencida, y por eso se reescribieron con la regla |
| NAT Gateway (horas) | ~33 | Decisión binaria: 1 o 2 gateways. No depende de usuarios |
| Route 53, KMS, ECR | ~1,5 | Ruido |

### Escalonado — salta de golpe al cruzar un umbral de disponibilidad

Acá está el grueso del delta dev→prod, y **el driver es el SLA, no la cantidad de usuarios**.

| Línea | dev | Salto | Bloqueado por |
|---|---:|---|---|
| **RDS** | ~50 | single-AZ → **Multi-AZ** (duplica) + cambio de clase | — (ya parametrizado) |
| **OpenSearch** | 26,91 | 1 nodo → 3 nodos Multi-AZ | **§1.1 — hardcodeado** |
| **ElastiCache** | 8,76 | 1 nodo → primary + réplica | **§1.1 — hardcodeado** |
| **EC2-Instances** | 55,92 | 1 nodo → 1 por AZ, y clase mayor | — |
| **ELB** | 15,44 | 1 ALB → 1 ALB, suben las LCUs | — |

### Proporcional al uso — lo único que escala con usuarios

| Línea | dev | Driver |
|---|---:|---|
| **Bedrock** | **1,51** | Tokens. **Es el único que escala lineal con la cantidad de usuarios**, y por eso multiplicar la factura de dev por un factor no funciona: esta línea se mueve en un orden de magnitud completamente distinto al resto |
| S3 | 0,02 | Tamaño del corpus |
| NAT-Bytes, transferencia | dentro de EC2-Other | GB egresados |
| CloudWatch | ~13 | Volumen de logs. El `audit` del control plane escala con la actividad del cluster |

---

## 4.bis El costo de LLM: forma del modelo (PROVISORIO)

> **Estado: provisorio a proposito.** El numero final se mide contra fuentes ya ingestadas y
> probando distintos modelos (decision del usuario, 2026-09-08). Lo que sigue **no es la
> estimacion**: es la forma del modelo y los parametros que la gobiernan, que no dependen de que
> modelo se elija y por eso se anotan ahora.

### La cadena que corre en cada consulta

El grafo **ramifica**, no encadena: `query_analyzer -> retriever -> reranker -> generator -> END`
(`rag/graph.py:208-240`). El **`validator` es una rama hermana** que termina tambien en `END`, y
sirve al endpoint de validacion de casos de prueba — **NO es una etapa del camino de consulta**.

Anotarlo importa porque la lectura natural es la contraria: el modulo se documenta como
*"query_analyzer, retriever, reranker, generator, validator"* (`rag/nodes/__init__.py:1`), en
orden, como si fueran cinco pasos de una tuberia. Contar el validator en cada consulta **triplica**
la estimacion, porque corre en Sonnet ($3/$15 por millon) contra el Haiku ($1/$5) del resto.

### El dial que gobierna el costo

El contexto recuperado es ~90% de los tokens de entrada, y sale de dos parametros:

| Parametro | Valor | Fuente |
|---|---:|---|
| `top_k` | **10** | `api/schemas/query.py:109` |
| `chunk_size` | **512** tokens | `application/services/chunking.py:90` |
| contexto por consulta | **~5.120 tokens** | producto de los dos |
| `llm_max_tokens` | 2048 (tope de salida) | `api/settings.py:368` |

Bajar `top_k` de 10 a 5 **corta el costo por consulta casi a la mitad**, a cambio de menos
evidencia por respuesta. **Es la palanca de costo mas grande del sistema, y no esta en la
infraestructura: son dos parametros de configuracion.** El tradeoff calidad-contra-costo es una
decision de producto, pendiente.

### El piso medido, y por que valida el modelo

Con **corpus vacio** —el estado de hoy— el costo observado fue **~US$ 0,0035 por consulta**
(recuerdo del usuario, no medicion instrumentada). La aritmetica lo reproduce desde la tabla de
tarifas de `application/services/pricing.py`: sin contexto, el generator recibe ~350 tokens y
emite ~300 (US$ 0,0019), mas el analyzer (US$ 0,001) da **~US$ 0,0029**.

Que el numero recordado y el derivado coincidan es la mejor validacion disponible de que el modelo
esta bien armado. **Y define claramente que es ese numero: el PISO del pipeline**, valido solo
mientras no haya corpus. No es el costo de una consulta en produccion.

### Como se refina

La aplicacion **ya registra** `input_tokens`, `output_tokens` y `total_tokens` por consulta
(`api/schemas/query.py:38-40`), y `pricing.py` ya calcula el costo con la tabla real. Con el corpus
cargado, **diez o quince consultas representativas alcanzan** para una media y una dispersion. No
hay que instrumentar nada.

---

## 5. Lo que este relevamiento NO puede determinar

Honestidad sobre los límites, porque un número inventado es peor que un hueco declarado.

| Ambigüedad | Estado | Qué la resolvería |
|---|---|---|
| **CloudWatch, KB vs onboarding** | Repartido **50/50 por conteo de log groups** (2 y 2). Es la atribución más débil del documento: el volumen puede ser muy desparejo, y tanto el `audit` de EKS como Container Insights de ECS son notoriamente verbosos | Cost Explorer agrupado por **recurso**, o el tamaño de cada log group |
| **EC2-Other, composición interna** | Estimado como ~2 NAT + EBS + datos | Cost Explorer por **usage type**: separa `NatGateway-Hours` de `NatGateway-Bytes` de `EBS:VolumeUsage.gp3` |
| **Secrets Manager** | Repartido por conteo aproximado | Listado de secretos por prefijo |

**Nota sobre los tags:** el provider aplica `default_tags` con `Stack = mobeats-kb` a todo recurso
creado por Terraform (`infra/terraform/providers.tf:6-13`), pero **eso no alcanza para atribuir por
tag en Cost Explorer**, por dos razones: los tags de asignación de costos **solo aplican desde que
se activan hacia adelante** en Billing, y hay recursos del KB que Terraform no crea —el **ALB**, que
lo genera el Load Balancer Controller desde las annotations del chart, y el **log group** del
control plane—. Para esos, agrupar por **recurso**.

En la práctica, **el prefijo de nombre resultó mejor discriminador que el tag**: `mobeats-kb-dev-*`
contra `tekiio-onboarding-dev-*` separa las dos apps sin configurar nada.

---

## 6. Deuda detectada durante el relevamiento

| Hallazgo | Impacto en costo | Acción |
|---|---|---|
| **OpenSearch y ElastiCache con Multi-AZ hardcodeado en `false`** | Bloquea la cotización de prod | Parametrizar por `environment`, como ya hace RDS |
| **Módulo Cognito provisionado con el IdP retirado** | **$0,00** — user pool sin MAUs no factura | Borrarlo del IaC. Es deuda de infra, no de gasto |
| `/aws/lambda/mobeats-kb-dev-cognito-pretoken` con retención **"Never expire"** | Marginal hoy, crece solo | Va con el borrado del módulo Cognito |
| `db.t4g.medium` al **4,61% de CPU** en dev | Sobredimensionado para la carga actual | No tocar dev; **sí implica que la clase de instancia de prod hay que justificarla con corpus y concurrencia reales, no escalando desde este número** |

---

## 7. Parametros de produccion — DEFINIDOS (2026-09-08)

| Parametro | Valor | Origen |
|---|---|---|
| Usuarios registrados | **100** | Decision del usuario |
| Consultas por usuario/dia | **50** | Decision del usuario |
| Volumen | **5.000 consultas/dia** = ~110.000/mes (22 habiles) | Derivado |
| **Concurrencia real** | **~0,6 sostenida, ~3 en rafaga** | Ley de Little: 0,28 req/s x 2 s de P95 |
| SLA | **99,9%** | **Ya comprometido**: `docs/requirements/prd-knowledge-platform-v1.0.0.md:445` |
| Aislamiento | **Cluster EKS propio**, toda la infra en `tekiio-prod-vpc` | Decision del usuario |
| Costo de LLM | **pendiente de medicion** | Ver §4.bis |

### Dos consecuencias que hay que resolver antes de aplicar

**1. El gate de k6 esta configurado a 200 VUs** (`prd-knowledge-platform-v1.0.0.md:292`) y corre en
staging antes de cada deploy a prod. La carga real es de **~3 concurrentes en rafaga**: los 200 VUs
son un umbral de *stress* y los 100 usuarios una entrada de *capacidad* — miden cosas distintas y
los dos pueden ser correctos. Pero si prod se dimensiona para la carga real, **el gate bloquea el
deploy**. O se ajusta el umbral, o se dimensiona para el umbral. Es una decision, no un rediseno.

**2. El SLA de 99,9% esta bloqueado por §1.1.** OpenSearch y ElastiCache no pueden ir Multi-AZ hoy
aunque se pague. Y la disponibilidad de una cadena es el **producto** de sus eslabones, no el
minimo: con Multi-AZ en todo, EKS x RDS x OpenSearch x ALB da ~99,79% compuesto, **por debajo del
objetivo**. Cumplir 99,9% end-to-end exige que cada componente supere ese numero, o degradar con
gracia cuando uno cae. Las cifras individuales son las publicadas por AWS y **conviene verificarlas
contra sus paginas de SLA antes de comprometerlas**, porque cambian.

---
## Procedencia

- **Costos**: AWS Cost Explorer, agrupado por servicio, marzo–agosto 2026. Se usa **agosto** por ser
  el último mes completo y por coincidir con julio dentro del 1,4%.
- **Infraestructura**: lectura de `infra/terraform/` excluyendo `.terraform/` (que es caché de
  módulos de terceros y no código del repo), `charts/mobeats-kb/values-dev.yaml`, y verificación en
  consola de RDS, Load Balancers, VPCs, IPs elásticas, NAT Gateways y log groups.
- **Cada atribución de este documento tiene su evidencia citada.** Donde no la hay, está declarado
  en §5 como no determinable.
