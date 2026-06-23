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
