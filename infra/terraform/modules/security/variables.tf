#############################################################
# Módulo security (Security Groups) — variables             #
#############################################################

variable "vpc_id" {
  description = "ID de la VPC (del remote_state de vpcs). Las SGs viven en esta VPC."
  type        = string
}

variable "name_prefix" {
  description = "Prefijo de naming (= project-environment, ej. mobeats-kb-staging)."
  type        = string
}

variable "rds_port" {
  description = "Puerto de PostgreSQL (RDS)."
  type        = number
  default     = 5432
}

variable "redis_port" {
  description = "Puerto de ElastiCache (Valkey / protocolo Redis)."
  type        = number
  default     = 6379
}

variable "opensearch_port" {
  description = "Puerto HTTPS de OpenSearch."
  type        = number
  default     = 443
}
