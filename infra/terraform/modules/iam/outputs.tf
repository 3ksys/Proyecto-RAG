#############################################################
# Módulo iam — outputs                                      #
# Estos ARNs se anotan en los ServiceAccounts del chart:     #
#   eks.amazonaws.com/role-arn = <arn>                       #
#############################################################

output "backend_role_arn" {
  description = "ARN del rol IRSA del backend (anotar el SA backend del chart)."
  value       = aws_iam_role.backend.arn
}

output "reset_role_arn" {
  description = "ARN del rol IRSA del Job de vaciado de dev (anotar el SA `mobeats-kb-reset` del chart). SEPARADO del backend: es el unico que puede borrar VERSIONES de S3."
  value       = aws_iam_role.reset.arn
}

output "ses_send_enabled" {
  description = "true si el rol del backend tiene el statement SesSendInvitation (ses_identity_arn configurada). Es solo el permiso: el envío lo prende el flag del chart."
  value       = var.ses_identity_arn != ""
}

output "external_secrets_role_arn" {
  description = "ARN del rol IRSA de External Secrets (anotar el SA del operator)."
  value       = aws_iam_role.external_secrets.arn
}
