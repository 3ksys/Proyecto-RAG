#############################################################
# Módulo data — RDS+pgvector · ElastiCache Valkey ·         #
# OpenSearch · S3. NO crea VPC ni SGs (los consume).        #
#############################################################

data "aws_caller_identity" "current" {}

locals {
  name_prefix   = "${var.project}-${var.environment}" # recursos (guiones): mobeats-kb-staging
  secret_prefix = "${var.project}/${var.environment}" # secrets (barras): mobeats-kb/staging (patrón External Secrets)

  is_prod = var.environment == "prod"

  # Derivados por entorno: prod = HA + protección; staging = efímero.
  multi_az            = local.is_prod
  deletion_protection = local.is_prod
  skip_final_snapshot = !local.is_prod
}

# Validar que las private_subnets están en >= 2 AZ distintas: el subnet group de
# RDS/ElastiCache lo EXIGE. Si están en la misma AZ, el apply falla — mejor fallar
# en plan con un mensaje claro que en el medio del apply.
data "aws_subnet" "private" {
  for_each = toset(var.private_subnets)
  id       = each.value
}

check "subnets_multi_az" {
  assert {
    condition     = length(distinct([for s in data.aws_subnet.private : s.availability_zone])) >= 2
    error_message = "Las private_subnets deben estar en >= 2 AZ distintas (lo exige el subnet group de RDS/ElastiCache)."
  }
}
