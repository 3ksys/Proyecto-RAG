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

  # CÓMO ROTAR ESTE TOKEN. `random_password` no tiene `keepers`, así que Terraform
  # lo trata como inmutable: una vez en el state NO se regenera solo, ni por un
  # apply normal ni al cambiar nada de acá. Rotar es un acto explícito:
  #
  #   terraform apply -replace=module.data.random_password.valkey_auth
  #
  # Es deliberado que sea explícito y no automático: la rotación invalida el token
  # viejo (ver `auth_token_update_strategy` abajo) y obliga a propagar el nuevo a
  # los pods, que leen el password vía ExternalSecret con refreshInterval de 1h.
  # El procedimiento completo — apply + force-sync de los ExternalSecrets + rollout
  # restart de api y worker — está en el runbook de rotación; sin la propagación
  # quedan hasta 60 min de pods autenticando con un token que ya no sirve.
}

resource "aws_elasticache_subnet_group" "valkey" {
  name       = "${local.name_prefix}-valkey"
  subnet_ids = var.private_subnets
  tags       = var.tags
}

resource "aws_elasticache_replication_group" "valkey" {
  replication_group_id = "${local.name_prefix}-valkey"
  # NO dice "blacklist JWT": esa se retiró con ADR-038 (Google no emite un `jti`
  # estable, la revocación vive en `users.status`/`tokens_valid_from`). Valkey sigue
  # vivo para la cola de Arq y el cache — "la blacklist se retiró" no es "Valkey se
  # retiró".
  description = "Valkey (cola Arq + cache) - ${local.name_prefix}"

  engine         = "valkey"
  engine_version = var.elasticache_engine_version
  node_type      = var.elasticache_node_type
  port           = 6379

  # Multi-AZ derivado del entorno, igual que RDS (`rds.tf:35`). Antes los tres
  # estaban HARDCODEADOS en el valor de dev, asi que un apply con
  # environment=prod habria dejado la cache sin réplica ni failover mientras la
  # base SI iba Multi-AZ.
  #
  # Los tres van juntos por construccion: `multi_az_enabled` EXIGE
  # `automatic_failover_enabled`, y el failover exige al menos 2 nodos. Separarlos
  # produce un error de validacion, no una configuracion a medias.
  num_cache_clusters         = local.multi_az ? 2 : 1
  automatic_failover_enabled = local.multi_az
  multi_az_enabled           = local.multi_az

  subnet_group_name  = aws_elasticache_subnet_group.valkey.name
  security_group_ids = [var.redis_security_group_id]

  # auth_token EXIGE transit encryption on. at-rest es buena práctica independiente.
  transit_encryption_enabled = true
  at_rest_encryption_enabled = true
  auth_token                 = random_password.valkey_auth.result

  # OBLIGATORIO en el provider AWS v6 (acá: 6.52): `auth_token_update_strategy` perdió
  # su default y debe declararse explícitamente cuando hay `auth_token` — sin esto un
  # cambio de token no aplica (ver guía de upgrade a v6 del provider).
  #
  # ROTATE vs SET: se elige ROTATE porque es lo que AWS aplicaba por default antes de
  # v6 — o sea, preserva el comportamiento con el que este cluster ya se creó, y el
  # cambio de v6 es puramente declarativo, no un cambio de semántica.
  #
  # NO asumir que ROTATE mantiene el token anterior válido durante la rotación: la doc
  # del provider sólo describe ROTATE para el caso de un cluster ANTES SIN password
  # (ahí admite el token nuevo Y acceso sin password), y no documenta qué pasa al
  # rotar un token existente. Por eso el runbook fuerza el sync de los ExternalSecrets
  # y reinicia api/worker inmediatamente después del apply, en vez de confiar en una
  # ventana de gracia que no está documentada.
  auth_token_update_strategy = "ROTATE"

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
