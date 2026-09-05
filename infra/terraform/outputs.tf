################################################################################
# Outputs del stack — alimentan el build/push de imágenes y los values de Helm.
################################################################################

output "ecr_image_repository_prefix" {
  description = "Valor para image.repository en values-<env>.yaml (el chart le suma /api y /frontend)."
  value       = module.registry.image_repository_prefix
}

output "ecr_repository_urls" {
  description = "URLs completas de los repos ECR (para docker build/push)."
  value       = module.registry.repository_urls
}

################################################################################
# EKS — para aws eks update-kubeconfig y como insumo del módulo iam/ (IRSA).
################################################################################
output "eks_cluster_name" {
  description = "Nombre del cluster (para aws eks update-kubeconfig)."
  value       = module.eks.cluster_name
}

output "eks_cluster_endpoint" {
  description = "Endpoint del API server."
  value       = module.eks.cluster_endpoint
}

output "eks_oidc_provider_arn" {
  description = "ARN del OIDC provider (IRSA) — insumo del módulo iam/."
  value       = module.eks.oidc_provider_arn
}

################################################################################
# Data — endpoints para values-dev.yaml de Helm (hoy REPLACE_ME).
################################################################################
output "data_rds_host" {
  description = "→ externalPostgres.host"
  value       = module.data.rds_host
}

output "data_elasticache_endpoint" {
  description = "→ externalRedis.host"
  value       = module.data.elasticache_primary_endpoint
}

output "data_opensearch_endpoint" {
  description = "→ externalOpenSearch.host"
  value       = module.data.opensearch_endpoint
}

output "data_s3_bucket" {
  description = "→ externalS3.bucket"
  value       = module.data.s3_bucket_name
}

################################################################################
# Cognito — bloque auth de values-dev.yaml.
################################################################################
output "cognito_issuer" {
  description = "→ auth.issuer"
  value       = module.cognito.issuer
}

output "cognito_jwks_uri" {
  description = "→ auth.jwksUri"
  value       = module.cognito.jwks_uri
}

output "cognito_audience" {
  description = "→ auth.audience (= frontend client_id, autogenerado por Cognito)"
  value       = module.cognito.frontend_client_id
}

################################################################################
# ACM — certificado del frontend (ALB HTTPS). DNS externo → los registros de
# validación se cargan a mano en el DNS de mobeats.io. Una vez ISSUED, el ARN va
# en la annotation alb.ingress.kubernetes.io/certificate-arn del Ingress.
################################################################################
output "frontend_cert_arn" {
  description = "ARN del cert wildcard ISSUED → alb.ingress.kubernetes.io/certificate-arn en values-dev."
  value       = one(aws_acm_certificate_validation.frontend[*].certificate_arn)
}

output "dns_zone_id" {
  description = "Zone ID de Route53 (para crear los CNAME de los subdominios → ALB tras el deploy)."
  value       = one(data.aws_route53_zone.main[*].zone_id)
}

output "frontend_domain" {
  description = "FQDN del frontend (host del Ingress + callback Cognito)."
  value       = var.frontend_domain
}

output "api_domain" {
  description = "FQDN del api (host del Ingress + NEXT_PUBLIC_API_URL del frontend)."
  value       = var.api_domain
}

output "cognito_hosted_ui_domain" {
  description = "Hosted UI de Cognito → NEXT_PUBLIC_COGNITO_DOMAIN del frontend (para el logout)."
  value       = "${module.cognito.domain}.auth.${var.region}.amazoncognito.com"
}

################################################################################
# IAM (IRSA) — ARNs para anotar los ServiceAccounts en el chart.
################################################################################
output "iam_backend_role_arn" {
  description = "Anotar el SA del backend: eks.amazonaws.com/role-arn"
  value       = module.iam.backend_role_arn
}

output "iam_reset_role_arn" {
  description = "Anotar el SA `mobeats-kb-reset` del chart (Job de vaciado de dev): eks.amazonaws.com/role-arn"
  value       = module.iam.reset_role_arn
}

output "iam_external_secrets_role_arn" {
  description = "Anotar el SA de External Secrets: eks.amazonaws.com/role-arn"
  value       = module.iam.external_secrets_role_arn
}

################################################################################
# IRSA de add-ons (Fase C) — ARNs para anotar los SA de cada add-on (Helm).
################################################################################
output "alb_controller_role_arn" {
  description = "Anotar el SA kube-system/aws-load-balancer-controller: eks.amazonaws.com/role-arn"
  value       = module.alb_controller_irsa.arn
}

output "ebs_csi_role_arn" {
  description = "Anotar el SA kube-system/ebs-csi-controller-sa: eks.amazonaws.com/role-arn"
  value       = module.ebs_csi_irsa.arn
}
