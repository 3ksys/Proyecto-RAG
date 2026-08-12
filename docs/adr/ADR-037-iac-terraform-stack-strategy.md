# ADR-037 — Organización del Terraform (B8): stacks aislados en monorepo, entornos por workspace, red por remote_state

| Campo | Valor |
|-------|-------|
| ID | ADR-037 |
| Fecha | 2026-06-22 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

B8 monta la infraestructura AWS del RAG (mobeats-kb). La organización del Terraform de la app NO es una decisión aislada: la org ya tiene un ecosistema de IaC establecido por DevOps (Fede), y un tercer proyecto (`onboarding`, web + backend en ECS + RDS) que también consume la red.

El repositorio base de red de Tekiio (`vpcs`) define una convención **autoritativa**:

- **Multi-stack**: `vpcs` es su propio stack. State remoto en un bucket compartido `tekiio-terraform-state`, con **key por stack** (`terraform-vpcs/terraform.tfstate`), **lock nativo de S3** (`use_lockfile = true`, sin DynamoDB), `encrypt = true`. Terraform `>= 1.14`, AWS provider `>= 6.0`.
- **Entornos por `workspace`** de Terraform (`dev`/`prod`), con `envs/<env>.tfvars`. El README lo declara explícito: *"la separación entre entornos se realiza con Terraform workspaces, no con repos separados"*.
- **Acoplamiento entre stacks por `terraform_remote_state`** (documentado con ejemplo): un consumidor lee los outputs publicados (`vpc_id`, `vpc_cidr_block`, `private_subnets`, `public_subnets`, `web_security_group_id`).
- **CI GitLab con OIDC** (sin claves estáticas), apply manual, `develop`→dev / `main`→prod.

Esto entra en conflicto con dos supuestos previos del proyecto:

1. El `design.md` de B0 (§1.2/§1.3) propuso separar entornos por **carpeta** (`infra/terraform/environments/{dev,prod}/`) — incompatible con la convención de workspaces de Tekiio.
2. El scaffold de B0 listó un módulo `network/` ("VPC, subnets, SG"). La red es **externa** (la crea y posee `vpcs`); el stack del RAG no debe crear VPC/subnets/NAT.

La decisión se tomó tras un análisis de tres estrategias (stack-único / multi-repo puro / híbrido) con verificación adversarial. ADR-014 (monorepo) es autoritativo y manda que `infra/` (Terraform B8) viva en el monorepo.

## Decisión

**Estrategia híbrida: stack aislado dentro del monorepo, alineado a la convención de Tekiio.**

1. **Ubicación**: el Terraform del RAG vive en `infra/terraform/` del monorepo (por ADR-014), pero se **opera como stack independiente**: key de state propia, lock propio, rol OIDC propio.
2. **State**: backend S3 en el bucket compartido `tekiio-terraform-state`, key `terraform-mobeats-kb/terraform.tfstate`, `region = us-east-1`, `encrypt = true`, **`use_lockfile = true`** (lock nativo de S3 — **NO DynamoDB**).
3. **Entornos por `workspace`** (`dev`, luego `prod`) con `envs/<env>.tfvars`. **Esto deroga la estructura `environments/{dev,prod}/` por carpeta** propuesta en el `design.md` de B0 (ver "Relación con otras decisiones").
4. **La red es externa**: se consume con `data "terraform_remote_state" "vpcs"` (read-only) apuntando a `key = "terraform-vpcs/terraform.tfstate"` + el `workspace` de red correspondiente (variable explícita, p. ej. `vpcs_workspace = "dev"`; **no** derivado de `terraform.workspace`). Se eligió `terraform_remote_state` sobre SSM Parameter Store como mecanismo de contrato.
5. **El módulo `network/` del scaffold se elimina/renombra a `security/`**: el stack del RAG NO crea VPC/subnets/NAT; a lo sumo define sus propios Security Groups. El nombre `network` se descarta porque invita a recrear la red ajena.
6. **`onboarding` queda en su propio repo** (multi-repo puro — no lo ata ADR-014), consumiendo la misma red por el mismo patrón `terraform_remote_state`, con state propio (`terraform-onboarding/`). Nunca comparte state ni lock con el RAG.

## Consecuencias

- **Aislamiento de blast radius**: states y locks separados por key. Un `apply` fallido del RAG (EKS/RDS/OpenSearch — los recursos más volátiles) no puede corromper el state ni los recursos de `vpcs` ni de `onboarding`. La red de Fede queda read-only para el RAG.
- **Alineación 1:1 con Tekiio** en lo que importa (bucket compartido, key-por-stack, lock S3 nativo, workspaces, OIDC). Fede lo lee sin curva de aprendizaje.
- **Least-privilege**: el rol OIDC del RAG solo necesita crear sus servicios + leer el state de `vpcs`; no permisos de VPC/NAT.
- **Acoplamiento al state interno de `vpcs`**: `terraform_remote_state` ata el RAG al layout del state de Fede y requiere `s3:GetObject` sobre ese state completo. Riesgo aceptado conscientemente; mitigación si escala el problema: migrar el contrato a SSM Parameter Store.
- **Bootstrap huevo-gallina**: ~~los runners K8s del CI (ADR-010, ns `mobeats-kb-infra`) viven en el EKS que crea este stack. El **primer `apply` de EKS debe correr local/manual**, no en un runner que aún no existe.~~ **Este riesgo NO existe en la práctica** (verificado 2026-07-28): el runner es `docker+machine` y **externo** al stack (cuenta Tekiio), así que no depende del EKS que este stack crea. El plan de runners dentro del cluster nunca se implementó — ver *Estado real del runner* en ADR-010.
- **OIDC**: el monorepo usa GitLab self-hosted (`git.mobeats.com.ar`, ADR-010), distinto de la instancia de Tekiio. Puede requerir un segundo OIDC provider en IAM + trust policy del rol del RAG — a confirmar antes del primer apply.
- **Gaps de red a coordinar con DevOps** (ver [b8-network-design.md](../architecture/b8-network-design.md)): tags de Kubernetes en subnets, ampliación del contrato de outputs de `vpcs` (`app_subnets`/`data_subnets`/`vpc_endpoint_ids`), capa de datos (o aceptar el mínimo de 4 subnets + SGs para dev), VPC endpoints, NAT (hoy `single_nat_gateway`), y mapeo de workspace `dev`↔`dev`.
- **CI con path-filtering**: los jobs de Terraform se aíslan con `rules:changes: ['infra/terraform/**']` para no dispararse en cada push de código de la app.

## Alternativas descartadas

### Stack único (red + RAG + onboarding en un solo state)

Blast radius catastrófico: un `apply` fallido en cualquier rincón bloquea el lock y puede dejar a medias la VPC que `onboarding` usa en prod. Obliga a importar/recrear la VPC soberana de Fede, rompiendo el ownership entre equipos. Acopla ciclos de vida opuestos (la red cambia ~1×/mes; el RAG itera semanal). Contradice [b8-network-design.md](../architecture/b8-network-design.md). Descartado.

### Multi-repo puro (Terraform del RAG en repo dedicado, estilo `vpcs`)

Técnicamente la opción más limpia y la que mejor encaja con el patrón "un repo = un stack" de Tekiio, **pero contradice ADR-014**, que manda `infra/` dentro del monorepo y descarta multi-repo como sobre-ingeniería para este equipo. El híbrido conserva todo lo que importa del multi-repo (aislamiento de state/lock/OIDC) sin violar ADR-014. Aplica, en cambio, a `onboarding` (que no está atado a ADR-014).

## Relación con otras decisiones

- **Deroga** la estructura `infra/terraform/environments/{dev,prod}/` por carpeta descrita en `openspec/changes/archive/bloque-0-fundacion/design.md` (§1.2 árbol, §1.3 rationale "Separar `modules` de `environments`"). Motivo: alinear con la convención autoritativa de workspaces de Tekiio. La separación por entorno se hace ahora con `terraform workspace` + `envs/<env>.tfvars`.
- **Revisa** el módulo `network/` del mismo scaffold B0: la red es externa; se reemplaza por `security/` (SGs propios) + consumo por `terraform_remote_state`.
- **Respeta** ADR-014 (monorepo) y ADR-010 (CI GitLab self-hosted).
- **Depende** del relevamiento de red en [b8-network-design.md](../architecture/b8-network-design.md).
