#############################################################
# Módulo cognito — outputs                                  #
# Rellenan el bloque auth de values-staging.yaml.            #
#############################################################

output "user_pool_id" {
  description = "ID del user pool."
  value       = aws_cognito_user_pool.this.id
}

output "issuer" {
  description = "→ auth.issuer (OIDC issuer del user pool)."
  value       = "https://cognito-idp.${var.region}.amazonaws.com/${aws_cognito_user_pool.this.id}"
}

output "jwks_uri" {
  description = "→ auth.jwksUri."
  value       = "https://cognito-idp.${var.region}.amazonaws.com/${aws_cognito_user_pool.this.id}/.well-known/jwks.json"
}

output "frontend_client_id" {
  description = "→ auth.audience (Cognito autogenera el client_id; ES el audience efectivo)."
  value       = aws_cognito_user_pool_client.frontend.id
}

output "domain" {
  description = "Prefijo del dominio Cognito (hosted UI / endpoints OAuth)."
  value       = aws_cognito_user_pool_domain.this.domain
}
