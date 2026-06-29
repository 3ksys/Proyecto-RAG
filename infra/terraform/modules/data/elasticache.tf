#############################################################
# ElastiCache Valkey (RECURSO NATIVO)                       #
# Nativo (no el módulo oficial) para adjuntar el SG existente #
# de security/ directamente, en vez de que el módulo cree    #
# su propio SG por CIDR. Cola Arq + blacklist JWT.           #
#############################################################

resource "random_password" "valkey_auth" {
  length = 32
  # Alfanumérico (sin especiales): el token va embebido en REDIS_URL como
  # rediss://:<token>@host — caracteres como '#' rompen el parseo de la URL (fragment).
  # 32 chars alfanuméricos = entropía de sobra para el auth_token de ElastiCache.
  special = false
}

resource "aws_elasticache_subnet_group" "valkey" {
  name       = "${local.name_prefix}-valkey"
  subnet_ids = var.private_subnets
  tags       = var.tags
}

resource "aws_elasticache_replication_group" "valkey" {
  replication_group_id = "${local.name_prefix}-valkey"
  description          = "Valkey (cola Arq + blacklist JWT) - ${local.name_prefix}"

  engine         = "valkey"
  engine_version = var.elasticache_engine_version
  node_type      = var.elasticache_node_type
  port           = 6379

  # Single-node en dev: cluster mode disabled, sin réplicas ni failover.
  num_cache_clusters         = 1
  automatic_failover_enabled = false
  multi_az_enabled           = false

  subnet_group_name  = aws_elasticache_subnet_group.valkey.name
  security_group_ids = [var.redis_security_group_id]

  # auth_token EXIGE transit encryption on. at-rest es buena práctica independiente.
  transit_encryption_enabled = true
  at_rest_encryption_enabled = true
  auth_token                 = random_password.valkey_auth.result

  apply_immediately = true

  tags = var.tags
}

# Auth token → Secrets Manager. Path mobeats-kb/{env}/valkey (patrón External Secrets,
# alinea con values-aws). El backend espera la K8s Secret con key 'redis-password'.
resource "aws_secretsmanager_secret" "valkey_auth" {
  name = "${local.secret_prefix}/valkey"
  tags = var.tags
}

resource "aws_secretsmanager_secret_version" "valkey_auth" {
  secret_id     = aws_secretsmanager_secret.valkey_auth.id
  secret_string = jsonencode({ "redis-password" = random_password.valkey_auth.result })
}
