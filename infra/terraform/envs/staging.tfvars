#############################################################
# Stack mobeats-kb (RAG) — entorno STAGING                  #
# Uso: terraform workspace select staging || terraform workspace new staging
#      terraform plan -var-file="envs/staging.tfvars"       #
# (entornos por WORKSPACE, no por carpetas — ver ADR-037)   #
#############################################################

project     = "mobeats-kb"
environment = "staging"
region      = "us-east-1"

# Red compartida (stack vpcs de Tekiio). SUPUESTO a confirmar con DevOps:
# vpcs expone workspaces dev/prod; mientras no exista un workspace 'staging' en la
# red, el RAG-staging consume el workspace 'dev' de vpcs. Confirmar con Fede.
vpcs_workspace = "dev"

# EKS — 1.34 (NO 1.33: sale de standard support el 29-jul-2026). Confirmar en EKS el día del apply.
kubernetes_version = "1.34"

# Data — bucket S3 de documentos raw (nombre global, único por entorno).
s3_bucket_name = "mobeats-kb-staging-raw"
