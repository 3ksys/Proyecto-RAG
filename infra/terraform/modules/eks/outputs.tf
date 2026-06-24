#############################################################
# Módulo eks — outputs                                      #
# Nombres MAPEADOS al contrato que espera el módulo iam/:    #
#   iam/ pidió oidc_provider_url  -> aquí mapeado desde      #
#            module.eks.cluster_oidc_issuer_url              #
#   iam/ pidió cluster_ca         -> aquí mapeado desde      #
#            module.eks.cluster_certificate_authority_data   #
#############################################################

output "cluster_name" {
  description = "Nombre del cluster EKS."
  value       = module.eks.cluster_name
}

output "cluster_endpoint" {
  description = "Endpoint del API server."
  value       = module.eks.cluster_endpoint
}

output "cluster_ca" {
  description = "CA del cluster (base64) para kubeconfig."
  value       = module.eks.cluster_certificate_authority_data
}

output "oidc_provider_arn" {
  description = "ARN del OIDC provider (IRSA) — requerido por el módulo iam/."
  value       = module.eks.oidc_provider_arn
}

output "oidc_provider_url" {
  description = "Issuer URL del OIDC provider — requerido por el módulo iam/."
  value       = module.eks.cluster_oidc_issuer_url
}

output "node_security_group_id" {
  description = "SG de los nodos creado por el módulo."
  value       = module.eks.node_security_group_id
}

output "cluster_security_group_id" {
  description = "SG del control plane creado por el módulo."
  value       = module.eks.cluster_security_group_id
}
