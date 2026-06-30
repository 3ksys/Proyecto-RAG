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

# EKS — 1.34 (NO 1.33: sale de standard support el 29-jul-2026). Confirmar en EKS el día del apply.
kubernetes_version = "1.34"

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
