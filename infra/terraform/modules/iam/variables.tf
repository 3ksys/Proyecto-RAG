#############################################################
# Módulo iam — variables (IRSA)                             #
#############################################################

variable "name_prefix" {
  description = "Prefijo de naming (= project-environment, ej. mobeats-kb-dev)."
  type        = string
}

variable "region" {
  description = "Región AWS."
  type        = string
}

# --- OIDC del cluster (del módulo eks) ---------------------------------------
variable "oidc_provider_arn" {
  description = "ARN del OIDC provider del cluster EKS."
  type        = string
}

variable "oidc_provider_url" {
  description = "Issuer URL del OIDC provider (con https://)."
  type        = string
}

# --- ServiceAccounts que asumen los roles (los crea el chart, anotados con el ARN) -
variable "app_namespace" {
  description = "Namespace donde corre el backend (api/worker). El chart debe crear el SA anotado."
  type        = string
}

variable "backend_service_account" {
  description = "Nombre del ServiceAccount del backend (api/worker). El chart lo crea con la anotación eks.amazonaws.com/role-arn."
  type        = string
  default     = "mobeats-kb-backend"
}

variable "reset_service_account" {
  description = "ServiceAccount del Job de vaciado de dev. SEPARADO del backend a propósito: es el único que puede borrar VERSIONES de S3 (ver el comentario del rol en main.tf)."
  type        = string
  default     = "mobeats-kb-reset"
}

variable "external_secrets_namespace" {
  description = "Namespace del External Secrets Operator."
  type        = string
  default     = "external-secrets"
}

variable "external_secrets_service_account" {
  description = "ServiceAccount del External Secrets Operator."
  type        = string
  default     = "external-secrets"
}

# --- Recursos a los que se acota cada rol (de los módulos data/) -------------
variable "s3_bucket_arn" {
  description = "ARN del bucket S3 raw (módulo data)."
  type        = string
}

variable "opensearch_domain_arn" {
  description = "ARN del dominio OpenSearch (módulo data) — para es:ESHttp* vía SigV4."
  type        = string
}

variable "secret_arns" {
  description = "ARNs de los secrets que lee External Secrets (RDS master + Valkey auth)."
  type        = list(string)
}

variable "bedrock_model_arns" {
  description = "ARNs de modelos Bedrock permitidos. Vacío → wildcard de foundation-models + inference-profiles de la región."
  type        = list(string)
  default     = []
}

variable "tags" {
  type    = map(string)
  default = {}
}
