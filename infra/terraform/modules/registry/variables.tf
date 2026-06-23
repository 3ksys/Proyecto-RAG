#############################################################
# Módulo registry (ECR) — variables                         #
#############################################################

variable "name_prefix" {
  description = "Prefijo de los repos ECR (= project-environment, p. ej. mobeats-kb-staging)."
  type        = string
}

variable "region" {
  description = "Región AWS (para componer la URL del registry)."
  type        = string
}

variable "repositories" {
  description = "Imágenes a crear como repos ECR (sufijo tras el prefijo)."
  type        = list(string)
  default     = ["api", "frontend"]
}

variable "image_tag_mutability" {
  description = "IMMUTABLE (recomendado: un tag = un digest) o MUTABLE."
  type        = string
  default     = "IMMUTABLE"

  validation {
    condition     = contains(["IMMUTABLE", "MUTABLE"], var.image_tag_mutability)
    error_message = "image_tag_mutability debe ser IMMUTABLE o MUTABLE."
  }
}

variable "scan_on_push" {
  description = "Escaneo de vulnerabilidades al hacer push."
  type        = bool
  default     = true
}

variable "lifecycle_keep_last" {
  description = "Cantidad de imágenes etiquetadas a retener por repo."
  type        = number
  default     = 10
}

variable "untagged_expire_days" {
  description = "Días tras los cuales se expiran las imágenes sin tag."
  type        = number
  default     = 14
}

variable "force_delete" {
  description = "Permite destruir el repo aunque contenga imágenes (cuidado en prod)."
  type        = bool
  default     = false
}
