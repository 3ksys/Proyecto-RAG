#############################################################
# Módulo registry (ECR) — outputs                           #
#############################################################

output "image_repository_prefix" {
  description = <<-EOT
    Prefijo del registry SIN el sufijo de imagen. Va directo a image.repository
    del chart Helm (el chart concatena /api y /frontend).
    Ej: 123456789012.dkr.ecr.us-east-1.amazonaws.com/mobeats-kb-staging
  EOT
  value       = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${var.region}.amazonaws.com/${var.name_prefix}"
}

output "repository_urls" {
  description = "URLs completas por imagen (para docker build/push). Ej: { api = \"...\", frontend = \"...\" }"
  value       = { for k, r in aws_ecr_repository.this : k => r.repository_url }
}

output "repository_arns" {
  description = "ARNs por imagen (para acotar las IAM policies de pull desde EKS)."
  value       = { for k, r in aws_ecr_repository.this : k => r.arn }
}
