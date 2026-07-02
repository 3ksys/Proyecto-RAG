#############################################################
# Módulo cognito — IdP del RAG en AWS (reemplaza Keycloak)  #
# El backend valida JWT vía issuer/jwks (OIDCAuthAdapter,    #
# IdP-agnóstico). El frontend hace login OIDC PKCE contra el #
# app client público. audience efectivo = client_id (Cognito #
# lo autogenera; no se puede nombrar "mobeats-backend").     #
#############################################################

locals {
  # URL base de la app para el link del email de invitación: la primera logout_url https
  # (ignora el http://localhost:3000 de dev). Fallback al primer elemento si no hubiera https.
  invite_app_url = try([for u in var.logout_urls : u if startswith(u, "https://")][0], var.logout_urls[0])
}

resource "aws_cognito_user_pool" "this" {
  name = "${var.name_prefix}-users"

  # ESSENTIALS es REQUISITO del trigger Pre-Token V2_0 (lambda_config abajo): V1_0 anda en
  # LITE, pero la customización de tokens V2_0/V3_0 exige Essentials o Plus (AWS docs). Los
  # pools creados post-2024 ya arrancan en ESSENTIALS por default; lo dejamos explícito para
  # que la dependencia viva en el IaC. En `terraform plan` no debería figurar cambio si el
  # pool ya estaba en Essentials.
  user_pool_tier = "ESSENTIALS"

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

  # Email de invitación (AdminCreateUser) branded para Tekiio. Placeholders OBLIGATORIOS de
  # Cognito: {username} y {####} (password temporal). El body se envía como HTML.
  # ⚠️ apply: agregar este bloque es update IN-PLACE del pool (no ForceNew). Igual, confirmá en
  #    `terraform plan` que diga "~ update in-place" y NO "-/+ replace" (recrear el pool cambia
  #    issuer/client_id y rompe todo lo cableado en values-dev.yaml). Si muestra replace → FRENÁ.
  admin_create_user_config {
    invite_message_template {
      email_subject = "RAG Tekiio - Nuevo usuario"
      email_message = <<-EOT
        Se ha dado de alta el nuevo usuario <b>{username}</b> y el password temporal es <b>{####}</b>. Puede ingresar a la plataforma de la base de conocimiento del RAG desde <a href="${local.invite_app_url}">aquí</a>.
      EOT
      # Cognito EXIGE sms_message (len>=6, con {username}+{####}) cuando hay invite_message_template,
      # aunque la entrega sea solo EMAIL. No se usa en la práctica; satisface la validación de la API.
      sms_message = "RAG Tekiio: usuario {username} / clave temporal {####}"
    }
  }

  # Custom attributes que alimentan los claims del token. Los setea el operador en el usuario
  # (admin-set-user-attributes); la Pre-Token Lambda (lambda.tf) los transforma a claims.
  # Cognito los expone como custom:org_id / custom:project_ids / custom:roles_json.
  #
  # ⚠️ AGREGAR schema a un pool EXISTENTE es IN-PLACE en el provider AWS >= 6 (el campo schema
  #    NO tiene ForceNew, verificado en el source del provider). PERO antes del apply confirmá
  #    en `terraform plan` que el pool diga "~ update in-place" y NO "-/+ destroy and then
  #    create": recrearlo destruiría el user pool (cambia issuer y client_id) y rompería todo
  #    lo cableado en values-dev.yaml. Si el plan muestra replace → FRENÁ.
  schema {
    name                     = "org_id"
    attribute_data_type      = "String"
    mutable                  = true
    required                 = false
    developer_only_attribute = false
    string_attribute_constraints {
      min_length = 0
      max_length = 64
    }
  }
  schema {
    name                     = "project_ids"
    attribute_data_type      = "String"
    mutable                  = true
    required                 = false
    developer_only_attribute = false
    string_attribute_constraints {
      min_length = 0
      max_length = 2048
    }
  }
  schema {
    name                     = "roles_json"
    attribute_data_type      = "String"
    mutable                  = true
    required                 = false
    developer_only_attribute = false
    string_attribute_constraints {
      min_length = 0
      max_length = 2048
    }
  }

  # Pre-Token-Generation V2_0 → inyecta org_id/project_ids/roles_json en el ID token.
  # V2_0 (no V1_0) porque project_ids viaja como ARRAY (V1_0 solo permite claims string).
  lambda_config {
    pre_token_generation_config {
      lambda_arn     = aws_lambda_function.pretoken.arn
      lambda_version = "V2_0"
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
