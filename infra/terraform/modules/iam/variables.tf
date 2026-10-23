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

# --- SES: envío de invitaciones (usuarios-invitacion-y-borrado, D8) -------------
# Las tres nacen VACÍAS y así se embarcan: sin identidad no existe ningún permiso de
# SES en el rol del backend. Se completan siguiendo
# docs/setup/invitaciones-ses-runbook.md, ANTES de prender el flag del chart.
variable "ses_identity_arn" {
  description = "ARN de la identidad SES verificada (dominio o casilla) desde la que se envían las invitaciones. Vacío → la política del backend no tiene ningún statement de SES."
  type        = string
  default     = ""
}

variable "ses_configuration_set_arn" {
  description = "ARN del configuration set de SES que usa el envío. Vacío → el statement cubre solo la identidad (el backend no manda ConfigurationSetName)."
  type        = string
  default     = ""
}

variable "ses_from_address" {
  description = "Remitente exacto de las invitaciones (debe coincidir con INVITATION_SENDER del chart). Condiciona el permiso con ses:FromAddress; obligatorio si ses_identity_arn no está vacío."
  type        = string
  default     = ""
}

variable "tags" {
  type    = map(string)
  default = {}
}
