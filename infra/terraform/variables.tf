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
    Versión de Kubernetes del cluster EKS. Default 1.34 (1.33 sale de standard support
    de EKS el 29-jul-2026 → caería a extended support, 6x el costo del control plane).
    Confirmar minors en standard support de EKS el día del apply. Ver ADR-037.
  EOT
  type        = string
  default     = "1.34"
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

variable "frontend_domain" {
  description = <<-EOT
    Dominio propio del frontend del entorno (ej. rag-kb-dev.mobeats.io). Usado por el
    certificado ACM y por el Ingress ALB HTTPS. Vacío = sin cert/dominio (no se crea el cert).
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
