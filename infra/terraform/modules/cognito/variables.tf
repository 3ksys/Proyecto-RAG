#############################################################
# Módulo cognito — variables                                #
#############################################################

variable "name_prefix" {
  description = "Prefijo de naming (= project-environment, ej. mobeats-kb-staging)."
  type        = string
}

variable "region" {
  description = "Región AWS (para construir issuer/jwks_uri)."
  type        = string
}

variable "callback_urls" {
  description = "Callback URLs OAuth del frontend (SPA). Deben ser https (o http://localhost para dev)."
  type        = list(string)
  default     = ["http://localhost:3000/auth/callback"]
}

variable "logout_urls" {
  description = "Logout URLs OAuth del frontend."
  type        = list(string)
  default     = ["http://localhost:3000"]
}

variable "mfa_configuration" {
  description = "MFA del user pool. OFF en staging; ON/OPTIONAL en prod."
  type        = string
  default     = "OFF"
}

variable "tags" {
  type    = map(string)
  default = {}
}
