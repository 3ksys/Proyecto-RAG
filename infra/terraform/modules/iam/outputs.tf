#############################################################
# Módulo iam — outputs                                      #
# Estos ARNs se anotan en los ServiceAccounts del chart:     #
#   eks.amazonaws.com/role-arn = <arn>                       #
#############################################################

output "backend_role_arn" {
  description = "ARN del rol IRSA del backend (anotar el SA backend del chart)."
  value       = aws_iam_role.backend.arn
}

output "external_secrets_role_arn" {
  description = "ARN del rol IRSA de External Secrets (anotar el SA del operator)."
  value       = aws_iam_role.external_secrets.arn
}
