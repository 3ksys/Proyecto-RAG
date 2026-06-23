#############################################################
# Módulo data — outputs                                     #
# Para Helm (values-staging.yaml) y para iam/ (acotar perms) #
#############################################################

# --- Endpoints para values-staging.yaml (hoy REPLACE_ME) ---------------------
output "rds_host" {
  description = "→ externalPostgres.host"
  value       = module.rds.db_instance_address
}

output "rds_port" {
  description = "→ externalPostgres.port"
  value       = module.rds.db_instance_port
}

output "rds_database_name" {
  description = "→ externalPostgres.database"
  value       = "mobeats_kb"
}

output "elasticache_primary_endpoint" {
  description = "→ externalRedis.host"
  value       = aws_elasticache_replication_group.valkey.primary_endpoint_address
}

output "elasticache_port" {
  description = "→ externalRedis.port"
  value       = 6379
}

output "opensearch_endpoint" {
  description = "→ externalOpenSearch.host (dominio HTTPS)"
  value       = aws_opensearch_domain.this.endpoint
}

output "s3_bucket_name" {
  description = "→ externalS3.bucket"
  value       = module.s3_raw.s3_bucket_id
}

output "s3_bucket_region" {
  description = "→ externalS3.region"
  value       = var.region
}

# --- ARNs para iam/ (least-privilege) ----------------------------------------
output "rds_master_user_secret_arn" {
  description = "ARN dinámico del secret gestionado por RDS (manage_master_user_password)."
  value       = module.rds.db_instance_master_user_secret_arn
}

output "valkey_auth_secret_arn" {
  description = "ARN del secret del auth token de Valkey (gestionado por TF)."
  value       = aws_secretsmanager_secret.valkey_auth.arn
}

output "s3_bucket_arn" {
  description = "Para acotar s3:GetObject/PutObject/ListBucket SOLO a este bucket."
  value       = module.s3_raw.s3_bucket_arn
}

output "opensearch_domain_arn" {
  description = "Para acotar es:ESHttp* en la identity policy del rol del backend (iam/)."
  value       = aws_opensearch_domain.this.arn
}
