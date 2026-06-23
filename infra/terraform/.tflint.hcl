# tflint config — buenas prácticas de Terraform.
# Plugin terraform: built-in (no requiere descarga). Reglas de naming, deprecated,
# variables tipadas, declaraciones sin uso, etc.

plugin "terraform" {
  enabled = true
  preset  = "recommended"
}

# Los módulos de este stack son INTERNOS (siempre se usan desde el root, nunca
# standalone) → heredan terraform{}/required_providers del root (versions.tf).
# Declararlos en cada módulo sería redundante para módulos no publicados.
rule "terraform_required_providers" {
  enabled = false
}

rule "terraform_required_version" {
  enabled = false
}

# Plugin AWS (reglas AWS-específicas: tipos de instancia válidos, etc.).
# Requiere `tflint --init` con red. Activar cuando se quiera el set completo:
#
# plugin "aws" {
#   enabled = true
#   version = "0.37.0"
#   source  = "github.com/terraform-linters/tflint-ruleset-aws"
# }
