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

# Frontend dev: dominio propio + ALB HTTPS. Cognito exige callback HTTPS salvo localhost,
# así que el frontend deployado necesita TLS. DNS de mobeats.io es EXTERNO (no Route53 acá) →
# la validación del cert y el registro al ALB se cargan a mano (ver outputs frontend_cert_*).
frontend_domain = "rag-kb-dev.mobeats.io"

# Callbacks OAuth: localhost (dev local) + el dominio real (frontend deployado).
cognito_callback_urls = [
  "http://localhost:3000/auth/callback",
  "https://rag-kb-dev.mobeats.io/auth/callback",
]
cognito_logout_urls = [
  "http://localhost:3000",
  "https://rag-kb-dev.mobeats.io",
]
