#############################################################
# Módulo eks — variables                                    #
#############################################################

variable "name" {
  description = "Nombre del cluster (= local.cluster_name, ej. mobeats-kb-dev)."
  type        = string
}

variable "kubernetes_version" {
  description = "Versión de Kubernetes del cluster. Mantenerla dentro del standard support de EKS: caer a extended cuesta 6x el control plane. La fecha de corte de cada versión se consulta en EKS, no se hardcodea en un comentario."
  type        = string
  default     = "1.35"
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
  # Graviton (arm64) para matchear el AMI ARM y la imagen arm64 del runner de CI.
  # m7g.large = 2 vCPU / 8 GiB (equivalente a m6i.large pero Graviton3, ~20% más barato).
  # OJO: si se cambia a una familia Intel/AMD hay que volver ami_type a x86_64 (van juntos).
  description = "Instancia del App NG (familia arm64/Graviton; debe coincidir con ami_type ARM)."
  type        = string
  default     = "m7g.large"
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

# Node group Ollama eliminado en B8 (embeddings por Bedrock a demanda, no self-hosted).
# Sus variables ollama_* se quitaron junto con el node group; ver eks/main.tf.

variable "tags" {
  description = "Tags adicionales (los default_tags del provider ya se aplican)."
  type        = map(string)
  default     = {}
}
