#############################################################
# Módulo eks — variables                                    #
#############################################################

variable "name" {
  description = "Nombre del cluster (= local.cluster_name, ej. mobeats-kb-dev)."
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

# --- Ollama node group (APAGADO — embeddings por Bedrock, B8) -----------------
# Scaled-to-zero (min=desired=0): la decisión B8 mueve los embeddings a Cohere en
# Amazon Bedrock a demanda (BedrockEmbeddingAdapter), así que el RAG en AWS NO usa
# Ollama. El node group se deja DEFINIDO (no eliminado) para poder revertir subiendo
# desired_size si alguna vez se quiere embeddings self-hosted. Con desired=0 y el taint
# dedicated=ollama (que nada tolera — ollama.enabled=false en values) no se crea ningún
# nodo → costo EC2 = 0. instance_type/max_size quedan como referencia para el revert.
variable "ollama_instance_type" {
  description = "Instancia del Ollama NG (referencia; el NG está scaled-to-zero, ver B8)."
  type        = string
  default     = "m6i.large"
}

variable "ollama_min_size" {
  type    = number
  default = 0
}

variable "ollama_desired_size" {
  type    = number
  default = 0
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
