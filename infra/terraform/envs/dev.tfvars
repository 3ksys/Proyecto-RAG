#############################################################
# Stack mobeats-kb (RAG) — entorno DEV                      #
# Uso: terraform workspace select dev || terraform workspace new dev
#      terraform plan -var-file="envs/dev.tfvars"           #
# (entornos por WORKSPACE, no por carpetas — ver ADR-037)   #
#############################################################

project     = "mobeats-kb"
environment = "dev"
region      = "us-east-1"

# La red de vpcs se consume en el MISMO workspace (terraform.workspace = "dev"):
# el entorno del RAG coincide 1:1 con el workspace de vpcs creado por DevOps.

# EKS — LA REGLA: nunca dejar que el cluster caiga a extended support, que cuesta
# $0,60/h contra $0,10/h (6x el control plane). La fecha de corte cambia con cada
# version, asi que NO se escribe acá: se consulta en la consola de EKS o con
# `aws eks describe-cluster`, y se confirma el día del apply.
#
# Estado al 2026-09-08: se sube 1.34 -> 1.35 porque el soporte estándar de 1.34
# termina el 1-dic-2026. Un salto de minor por vez; EKS no admite saltar dos.
kubernetes_version = "1.35"

# Data — bucket S3 de documentos raw (nombre global, único por entorno).
s3_bucket_name = "mobeats-kb-dev-raw"

# DNS / TLS (Fase F) — hosted zone Route53 EN ESTA cuenta (tekiio.mobeats.io). El cert es
# wildcard *.tekiio.mobeats.io (cubre frontend + api) y se valida solo por Route53.
dns_zone_name   = "tekiio.mobeats.io"
frontend_domain = "rag-kb-dev.tekiio.mobeats.io"
api_domain      = "api-rag-kb-dev.tekiio.mobeats.io"

# Callbacks OAuth: localhost (dev local) + el frontend deployado (HTTPS, exigido por Cognito).
cognito_callback_urls = [
  "http://localhost:3000/auth/callback",
  "https://rag-kb-dev.tekiio.mobeats.io/auth/callback",
]
cognito_logout_urls = [
  "http://localhost:3000",
  "https://rag-kb-dev.tekiio.mobeats.io",
]

# SES — envío de invitaciones (usuarios-invitacion-y-borrado). Se embarcan VACÍAS: sin
# identidad, el rol del backend no tiene ningún permiso de SES. Para encenderlo, seguir
# docs/setup/invitaciones-ses-runbook.md (estas tres se aplican ANTES de prender
# `invitationEmailEnabled` en values-dev.yaml).
ses_identity_arn          = ""
ses_configuration_set_arn = ""
ses_from_address          = ""
