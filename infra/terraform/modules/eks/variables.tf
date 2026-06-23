#############################################################
# Módulo eks — variables                                    #
#############################################################

variable "name" {
  description = "Nombre del cluster (= local.cluster_name, ej. mobeats-kb-staging)."
  type        = string
}

variable "kubernetes_version" {
  description = "Versión de Kubernetes. Default 1.34 (1.33 sale de standard support el 29-jul-2026)."
  type        = string
  default     = "1.34"
}

variable "vpc_id" {
  description = "ID de la VPC (del remote_state de vpcs)."
  type        = string
}

variable "subnet_ids" {
  description = "Subnets privadas (>= 2 AZ) para control plane y nodos."
  type        = list(string)
}

variable "app_security_group_id" {
  description = "SG de los workloads del RAG (módulo security). Se adjunta a AMBOS node groups."
  type        = string
}

# --- Endpoint del API server -------------------------------------------------
# Default: PRIVADO (acceso operativo por SSM). Sin exposición pública.
variable "endpoint_public_access" {
  description = "Exponer el endpoint público del API server. Default false (acceso por SSM)."
  type        = bool
  default     = false
}

variable "endpoint_public_access_cidrs" {
  description = "CIDRs permitidos si endpoint_public_access=true. NUNCA 0.0.0.0/0."
  type        = list(string)
  default     = []

  validation {
    condition     = !contains(var.endpoint_public_access_cidrs, "0.0.0.0/0")
    error_message = "Prohibido 0.0.0.0/0 en endpoint_public_access_cidrs: no exponer el API server a todo internet."
  }
}

# --- App node group (api/worker/frontend + runners CI) -----------------------
variable "app_instance_type" {
  description = "Instancia del App NG."
  type        = string
  default     = "m6i.large"
}

variable "app_min_size" {
  type    = number
  default = 1
}

variable "app_desired_size" {
  type    = number
  default = 1
}

variable "app_max_size" {
  type    = number
  default = 3
}

# --- Ollama node group (embeddings bge-m3, CPU) ------------------------------
# m6i.large (8GB): bge-m3 (~567M params) usa <2.5GB residente. El OOM se previene
# con requests/limits en Helm, no con más RAM.
variable "ollama_instance_type" {
  description = "Instancia del Ollama NG (embeddings bge-m3, CPU)."
  type        = string
  default     = "m6i.large"
}

variable "ollama_min_size" {
  type    = number
  default = 1
}

variable "ollama_desired_size" {
  type    = number
  default = 1
}

variable "ollama_max_size" {
  type    = number
  default = 2
}

variable "tags" {
  description = "Tags adicionales (los default_tags del provider ya se aplican)."
  type        = map(string)
  default     = {}
}
