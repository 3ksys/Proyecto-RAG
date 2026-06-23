#############################################################
# Project / environment                                     #
#############################################################

variable "project" {
  description = "Nombre del proyecto/stack (prefijo de naming)."
  type        = string
  default     = "mobeats-kb"
}

variable "environment" {
  description = "Entorno del stack (staging | prod). Debe coincidir con el workspace seleccionado."
  type        = string
}

variable "region" {
  description = "Región AWS."
  type        = string
  default     = "us-east-1"
}

#############################################################
# Consumo de la red compartida (stack vpcs de Tekiio)       #
# Ver ADR-037 + b8-network-design.md.                       #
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

variable "vpcs_workspace" {
  description = <<-EOT
    Workspace del stack vpcs a consumir. SUPUESTO a confirmar con DevOps (Fede):
    vpcs hoy expone workspaces dev/prod; el RAG arranca en 'staging' y mapea al
    workspace de red acordado. Se pasa EXPLÍCITO (no se deriva de terraform.workspace),
    porque vpcs no tiene un workspace 'staging'. Ver ADR-037.
  EOT
  type        = string
}
