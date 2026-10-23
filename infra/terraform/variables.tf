#############################################################
# Project / environment                                     #
#############################################################

variable "project" {
  description = "Nombre del proyecto/stack (prefijo de naming)."
  type        = string
  default     = "mobeats-kb"
}

variable "environment" {
  description = "Entorno del stack (dev | prod). Debe coincidir con el workspace seleccionado."
  type        = string
}

variable "region" {
  description = "Región AWS."
  type        = string
  default     = "us-east-1"
}

variable "kubernetes_version" {
  description = <<-EOT
    Versión de Kubernetes del cluster EKS.

    REGLA: mantenerla dentro del standard support de EKS. Caer a extended support
    cuesta $0,60/h contra $0,10/h — 6x el control plane, de ~$73 a ~$438/mes.

    La fecha de corte de cada versión NO se escribe acá porque se mueve con cada
    upgrade y queda falsa en silencio: se consulta en la consola de EKS o con
    `aws eks describe-cluster`. Al 2026-09-08 el default es 1.35, y el soporte
    estándar de la 1.34 que reemplaza termina el 1-dic-2026.
    Confirmar minors en standard support de EKS el día del apply. Ver ADR-037.
  EOT
  type        = string
  default     = "1.35"
}

#############################################################
# Consumo de la red compartida (stack vpcs de Tekiio)       #
# Ver ADR-037 + b8-network-design.md.                       #
# El workspace de vpcs que se consume = terraform.workspace #
# (dev/prod): el entorno del RAG coincide 1:1 con el de la   #
# red. Ver remote-state.tf.                                  #
#############################################################

variable "vpcs_state_bucket" {
  description = "Bucket S3 del state compartido de Tekiio."
  type        = string
  default     = "tekiio-terraform-state"
}

variable "vpcs_state_key" {
  description = "Key (base, sin prefijo de workspace) del state del stack vpcs."
  type        = string
  default     = "terraform-vpcs/terraform.tfstate"
}

variable "s3_bucket_name" {
  description = "Nombre (global) del bucket S3 de documentos raw. Por entorno (ej. mobeats-kb-dev-raw)."
  type        = string
}

variable "dns_zone_name" {
  description = <<-EOT
    Hosted zone de Route53 (en esta cuenta) bajo la que viven los subdominios del entorno
    (ej. tekiio.mobeats.io). Se usa para el cert wildcard *.<zona> y para validarlo por DNS
    automáticamente. Vacío = sin cert/dominio (no se crea ACM ni records).
  EOT
  type        = string
  default     = ""
}

variable "frontend_domain" {
  description = <<-EOT
    FQDN del frontend del entorno (ej. rag-kb-dev.tekiio.mobeats.io). Lo cubre el cert
    wildcard; se usa en los callbacks de Cognito y como referencia del Ingress.
  EOT
  type        = string
  default     = ""
}

variable "api_domain" {
  description = <<-EOT
    FQDN del api del entorno (ej. api-rag-kb-dev.tekiio.mobeats.io). Lo cubre el cert
    wildcard; el frontend lo usa como NEXT_PUBLIC_API_URL y el api lo permite por CORS.
  EOT
  type        = string
  default     = ""
}

variable "cognito_callback_urls" {
  description = "Callback URLs OAuth del frontend (SPA). Ajustar al dominio real del entorno."
  type        = list(string)
  default     = ["http://localhost:3000/auth/callback"]
}

variable "cognito_logout_urls" {
  description = "Logout URLs OAuth del frontend."
  type        = list(string)
  default     = ["http://localhost:3000"]
}

# --- SES: envío de invitaciones (usuarios-invitacion-y-borrado) ---------------
# Pasan tal cual al módulo iam. Vacías = sin permiso de SES (así se embarcan).
# Runbook: docs/setup/invitaciones-ses-runbook.md.
variable "ses_identity_arn" {
  description = "ARN de la identidad SES verificada para las invitaciones. Vacío → sin statement de SES en el rol del backend."
  type        = string
  default     = ""
}

variable "ses_configuration_set_arn" {
  description = "ARN del configuration set de SES (opcional)."
  type        = string
  default     = ""
}

variable "ses_from_address" {
  description = "Remitente exacto de las invitaciones (= INVITATION_SENDER del chart). Obligatorio si ses_identity_arn no está vacío."
  type        = string
  default     = ""
}
