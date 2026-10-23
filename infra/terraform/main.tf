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
# EKS — cluster + node group app (sin Ollama). Módulo oficial v21.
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
# (values-dev.yaml) y ARNs para iam/. OpenSearch con IAM/SigV4 (sin FGAC).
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
  # dev efímero permite destroy limpio; prod nunca lo hereda.
  s3_force_destroy = var.environment != "prod"
}

################################################################################
# Cognito — IdP del RAG en AWS (reemplaza Keycloak). Expone issuer/jwks/client_id
# para el bloque auth de values-dev.yaml. audience efectivo = frontend_client_id.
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

# Password del rol Postgres `mobeats_identity`, que el ExternalSecret
# `mobeats-kb-app` interpola en `IDENTITY_DATABASE_URL`.
#
# Se crea FUERA de terraform (`aws secretsmanager create-secret`, ver
# infra/secrets/README.md §1) y acá sólo se LEE, a diferencia del auth token de
# valkey que sí genera terraform con `random_password`. La asimetría es
# deliberada: un `random_password` queda en texto plano en el state, y esta
# password es la del ÚNICO rol cuyo predicado sobre `users` es agnóstico de org
# — con el GUC sin setear ve todas las filas de todas las organizaciones,
# incluido `idp_subject`. Sacarla de un literal commiteado para meterla en el
# state no sería una mejora.
#
# Se referencia por NOMBRE, no por ARN: Secrets Manager le agrega un sufijo
# aleatorio al ARN (`...identity-YIwjbL`), así que hardcodearlo ataría el plan a
# un secreto irrepetible — si alguien lo borra y lo recrea, el sufijo cambia.
#
# El nombre se ARMA con las variables, mismo patrón `{project}/{env}/...` que
# `modules/data/elasticache.tf` usa para el auth token de valkey. Escribirlo
# literal como `mobeats-kb/dev/identity` haría que `apply:prod` buscara el
# secreto de DEV: el plan de prod pasaría y el permiso quedaría apuntando al
# entorno equivocado.
#
# PRECONDICIÓN: el secreto tiene que existir ANTES del apply. Un `data` sobre un
# secreto ausente falla el plan con "couldn't find resource", que es el fallo
# correcto — ruidoso y antes de tocar nada.
data "aws_secretsmanager_secret" "identity" {
  name = "${var.project}/${var.environment}/identity"
}

# google-idp-and-backend-session. Los DOS secretos que el flip del IdP agrega, con el
# mismo tratamiento que `identity` de arriba y por las mismas razones: referenciados por
# NOMBRE (Secrets Manager le pega un sufijo aleatorio al ARN), armados con las variables
# (un literal `mobeats-kb/dev/...` haría que `apply:prod` apunte al secreto de DEV), y
# creados A MANO antes del apply.
#
# NO los crea terraform, y eso es deliberado en los dos casos:
#   - `google-oauth` lo emite la consola de GCP; no hay nada que generar acá.
#   - `session-token` es el par RS256 con el que el api firma su token de sesión. Un
#     `random_password`/`tls_private_key` dejaría la CLAVE PRIVADA en texto plano en el
#     state, y con ella se puede firmar un token válido para cualquier usuario. Mismo
#     razonamiento que la password de `identity`: sacarla de un literal para meterla en el
#     state no sería una mejora.
#
# PRECONDICIÓN, igual que arriba: si no existen, el plan falla con "couldn't find
# resource" antes de tocar nada. Ése es el fallo correcto.
data "aws_secretsmanager_secret" "google_oauth" {
  name = "${var.project}/${var.environment}/google-oauth"
}

data "aws_secretsmanager_secret" "session_token" {
  name = "${var.project}/${var.environment}/session-token"
}

# drive-sync-event-log: la password del rol de barrido `mobeats_drive_sync`, que el
# ExternalSecret `mobeats-kb-app` usa para armar DRIVE_SYNC_DATABASE_URL. El rol nace
# NOLOGIN y quien despliega le pone password con un ALTER ROLE; este secret es donde
# vive esa password.
data "aws_secretsmanager_secret" "drive_sync" {
  name = "${var.project}/${var.environment}/drive-sync"
}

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
  # Lista de ARNs EXACTOS, no un wildcard: cada secreto nuevo que External
  # Secrets tenga que leer se agrega acá o su ExternalSecret queda en
  # SecretSyncedError por acceso denegado — y el síntoma apunta al
  # ExternalSecret, no al IAM.
  secret_arns = [
    module.data.rds_master_user_secret_arn,
    module.data.valkey_auth_secret_arn,
    data.aws_secretsmanager_secret.identity.arn,
    # google-idp-and-backend-session: leídos por el ExternalSecret `mobeats-kb-app`
    # (infra/secrets/40-external-secret-app.yaml) para poblar OIDC_CLIENT_SECRET y el par
    # SESSION_TOKEN_*. Sin estas dos líneas los secretos EXISTEN y el ExternalSecret queda
    # en SecretSyncedError por acceso denegado — el síntoma que el comentario de arriba
    # advierte, apuntando al ExternalSecret y no al IAM.
    data.aws_secretsmanager_secret.google_oauth.arn,
    data.aws_secretsmanager_secret.session_token.arn,
    # drive-sync-event-log. MEDIDO, no supuesto: sin esta linea el secret EXISTE y se lee
    # perfecto con credenciales de administrador, pero el operador de External Secrets usa
    # OTRA identidad y queda en `SecretSyncedError: could not get secret data from provider`.
    # Es el tercer caso del mismo sintoma en este archivo.
    data.aws_secretsmanager_secret.drive_sync.arn,
  ]

  # usuarios-invitacion-y-borrado: permiso SES del backend. Vacías → sin statement.
  # Se completan con docs/setup/invitaciones-ses-runbook.md.
  ses_identity_arn          = var.ses_identity_arn
  ses_configuration_set_arn = var.ses_configuration_set_arn
  ses_from_address          = var.ses_from_address
}
