#############################################################
# Módulo cognito — IdP del RAG en AWS (reemplaza Keycloak)  #
# El backend valida JWT vía issuer/jwks (OIDCAuthAdapter,    #
# IdP-agnóstico). El frontend hace login OIDC PKCE contra el #
# app client público. audience efectivo = client_id (Cognito #
# lo autogenera; no se puede nombrar "mobeats-backend").     #
#############################################################

resource "aws_cognito_user_pool" "this" {
  name = "${var.name_prefix}-users"

  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]

  password_policy {
    minimum_length    = 12
    require_lowercase = true
    require_uppercase = true
    require_numbers   = true
    require_symbols   = true
  }

  mfa_configuration = var.mfa_configuration

  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  tags = var.tags
}

# Dominio del hosted UI / endpoints OAuth. El prefijo es ÚNICO GLOBAL — si está
# tomado, ajustar (ej. sufijo de account_id).
resource "aws_cognito_user_pool_domain" "this" {
  domain       = var.name_prefix
  user_pool_id = aws_cognito_user_pool.this.id
}

# App client del FRONTEND (SPA pública: PKCE, sin secret).
resource "aws_cognito_user_pool_client" "frontend" {
  name         = "${var.name_prefix}-frontend"
  user_pool_id = aws_cognito_user_pool.this.id

  generate_secret = false # SPA → PKCE, sin client secret

  allowed_oauth_flows                  = ["code"]
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_scopes                 = ["openid", "email", "profile"]

  callback_urls = var.callback_urls
  logout_urls   = var.logout_urls

  supported_identity_providers = ["COGNITO"]

  explicit_auth_flows = [
    "ALLOW_USER_SRP_AUTH",
    "ALLOW_REFRESH_TOKEN_AUTH",
  ]
}
