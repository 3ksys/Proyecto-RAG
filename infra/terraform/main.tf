################################################################################
# Composición del stack mobeats-kb (RAG). Cada módulo se enchufa acá.
# La red NO se crea: se consume read-only en remote-state.tf (locals.*).
################################################################################

################################################################################
# Registry (ECR) — repos api/frontend. Autónomo: no depende de la red.
# Para aplicar SOLO esto sin el remote_state de vpcs: terraform apply -target=module.registry
################################################################################
module "registry" {
  source = "./modules/registry"

  name_prefix          = "${var.project}-${var.environment}"
  region               = var.region
  repositories         = ["api", "frontend"]
  image_tag_mutability = "IMMUTABLE"
  scan_on_push         = true
  lifecycle_keep_last  = 10
  untagged_expire_days = 14
}

################################################################################
# Security Groups — frontera cómputo↔datos. Depende de la red (local.vpc_id del
# remote_state de vpcs), así que NO es autónomo: requiere el state de Tekiio.
# app_security_group_id → lo consume eks/ ; los *_sg → los consume data/.
################################################################################
module "security" {
  source = "./modules/security"

  name_prefix = "${var.project}-${var.environment}"
  vpc_id      = local.vpc_id
}

################################################################################
# EKS — cluster + node groups (app + ollama). Módulo oficial v21.
# Endpoint PRIVADO (acceso por SSM). Depende de la red (subnets) y de security/
# (app-sg). Expone el OIDC provider que consumirá iam/. Ver ADR-037.
# Bootstrap: el PRIMER apply corre local/manual (los runners CI viven en este EKS).
################################################################################
module "eks" {
  source = "./modules/eks"

  name                  = local.cluster_name
  kubernetes_version    = var.kubernetes_version
  vpc_id                = local.vpc_id
  subnet_ids            = local.private_subnets
  app_security_group_id = module.security.app_security_group_id

  # Endpoint privado: acceso operativo y bootstrap por SSM (decisión confirmada).
  endpoint_public_access = false
}

################################################################################
# Data — RDS+pgvector · ElastiCache Valkey · OpenSearch · S3.
# Consume la red (subnets) y los SGs de security/. Expone endpoints para Helm
# (values-staging.yaml) y ARNs para iam/. OpenSearch con IAM/SigV4 (sin FGAC).
################################################################################
module "data" {
  source = "./modules/data"

  project     = var.project
  environment = var.environment
  region      = var.region

  private_subnets = local.private_subnets

  rds_security_group_id        = module.security.rds_security_group_id
  redis_security_group_id      = module.security.redis_security_group_id
  opensearch_security_group_id = module.security.opensearch_security_group_id

  s3_bucket_name = var.s3_bucket_name
  # staging efímero permite destroy limpio; prod nunca lo hereda.
  s3_force_destroy = var.environment != "prod"
}

################################################################################
# Cognito — IdP del RAG en AWS (reemplaza Keycloak). Expone issuer/jwks/client_id
# para el bloque auth de values-staging.yaml. audience efectivo = frontend_client_id.
################################################################################
module "cognito" {
  source = "./modules/cognito"

  name_prefix   = "${var.project}-${var.environment}"
  region        = var.region
  callback_urls = var.cognito_callback_urls
  logout_urls   = var.cognito_logout_urls
}

################################################################################
# IAM (IRSA) — roles del backend (S3+Bedrock+OpenSearch) y External Secrets.
# Va ÚLTIMO: consume el OIDC de eks y los ARNs de data. El ALB Controller IRSA
# se crea en la fase de add-ons. Los SA los crea el chart (anotados con el ARN).
################################################################################
module "iam" {
  source = "./modules/iam"

  name_prefix = "${var.project}-${var.environment}"
  region      = var.region

  oidc_provider_arn = module.eks.oidc_provider_arn
  oidc_provider_url = module.eks.oidc_provider_url

  # El backend corre en el namespace del entorno; el chart crea el SA anotado.
  app_namespace = "${var.project}-${var.environment}"

  s3_bucket_arn         = module.data.s3_bucket_arn
  opensearch_domain_arn = module.data.opensearch_domain_arn
  secret_arns = [
    module.data.rds_master_user_secret_arn,
    module.data.valkey_auth_secret_arn,
  ]
}
