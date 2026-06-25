#############################################################
# Módulo data — variables                                   #
#############################################################

variable "project" {
  description = "Nombre del proyecto (para naming con guiones y paths de secrets con barras)."
  type        = string
}

variable "environment" {
  description = "Entorno (dev | prod). Deriva multi_az, deletion_protection, skip_final_snapshot."
  type        = string
}

variable "region" {
  description = "Región AWS."
  type        = string
}

variable "private_subnets" {
  description = "Subnets privadas (>= 2 AZ). RDS/ElastiCache usan las 2; OpenSearch single-node usa 1."
  type        = list(string)
}

variable "rds_security_group_id" {
  description = "SG para RDS (del módulo security)."
  type        = string
}

variable "redis_security_group_id" {
  description = "SG para ElastiCache (del módulo security)."
  type        = string
}

variable "opensearch_security_group_id" {
  description = "SG para OpenSearch (del módulo security)."
  type        = string
}

# --- RDS ---------------------------------------------------------------------
variable "rds_instance_class" {
  type    = string
  default = "db.t4g.medium"
}

variable "rds_engine_version" {
  description = "Versión PostgreSQL para RDS. Major-only ('16') → RDS usa la última minor disponible (siempre >= 16.5, requerido por pgvector 0.8/HNSW). Evita el error 'Cannot find version X.Y' al deprecarse minors; con auto_minor_version_upgrade el prefijo no genera drift."
  type        = string
  default     = "16"
}

variable "rds_allocated_storage" {
  type    = number
  default = 20
}

variable "rds_max_allocated_storage" {
  type    = number
  default = 100
}

# --- ElastiCache (Valkey) ----------------------------------------------------
variable "elasticache_node_type" {
  type    = string
  default = "cache.t4g.micro"
}

variable "elasticache_engine_version" {
  description = "Versión Valkey. Confirmar disponibilidad en us-east-1 (aws elasticache describe-cache-engine-versions --engine valkey)."
  type        = string
  default     = "7.2"
}

# --- OpenSearch --------------------------------------------------------------
variable "opensearch_instance_type" {
  type    = string
  default = "t3.small.search"
}

variable "opensearch_engine_version" {
  description = "Versión OpenSearch. Confirmar disponibilidad en us-east-1 (aws opensearch list-versions)."
  type        = string
  default     = "OpenSearch_2.17"
}

variable "opensearch_ebs_volume_size" {
  type    = number
  default = 20
}

variable "create_opensearch_service_linked_role" {
  description = "Crear el service-linked role de OpenSearch. Default false: la mayoría de cuentas ya lo tienen (crearlo de nuevo falla)."
  type        = bool
  default     = false
}

# --- S3 ----------------------------------------------------------------------
variable "s3_bucket_name" {
  description = "Nombre del bucket de documentos raw (global). Ej: mobeats-kb-dev-raw."
  type        = string
}

variable "s3_force_destroy" {
  description = "Permite destruir el bucket con objetos. true en dev (efímero), false en prod."
  type        = bool
  default     = false
}

variable "tags" {
  type    = map(string)
  default = {}
}
