# Consumo READ-ONLY de la red base de Tekiio (stack vpcs) vía terraform_remote_state.
# El RAG NO crea VPC/subnets/NAT: las lee del state del stack vpcs. Ver ADR-037.
#
# OJO (verificación adversarial): con backend S3 + workspaces, el state real de vpcs
# vive bajo env:/<workspace>/<key>. Por eso 'workspace' va EXPLÍCITO (var.vpcs_workspace,
# p. ej. "dev"), NO terraform.workspace — el RAG arranca en 'staging' y vpcs no tiene
# ese workspace. 'encrypt' NO se incluye acá: en un data source de remote_state se ignora
# (solo aplica al backend de escritura, en backend.tf).
data "terraform_remote_state" "vpcs" {
  backend = "s3"

  config = {
    bucket = var.vpcs_state_bucket
    key    = var.vpcs_state_key
    region = var.region
  }

  workspace = var.vpcs_workspace
}

# SUPUESTO a verificar con Fede antes del primer plan/apply: nombres y TIPOS exactos
# de los outputs publicados por vpcs. Hoy (según vpcs-main/outputs.tf) son:
#   vpc_id (string), vpc_cidr_block (string),
#   private_subnets (list(string)), public_subnets (list(string)),
#   web_security_group_id (string).
# El RAG necesitará ADEMÁS app_subnets / data_subnets / vpc_endpoint_ids → ampliar el
# contrato de outputs de vpcs (coordinar con DevOps; ver b8-network-design.md §3 / §5).
locals {
  vpc_id          = data.terraform_remote_state.vpcs.outputs.vpc_id
  vpc_cidr_block  = data.terraform_remote_state.vpcs.outputs.vpc_cidr_block
  private_subnets = data.terraform_remote_state.vpcs.outputs.private_subnets
  public_subnets  = data.terraform_remote_state.vpcs.outputs.public_subnets
  web_sg_id       = data.terraform_remote_state.vpcs.outputs.web_security_group_id

  # Naming derivado (mismo patrón que vpcs-main: "${project}-${environment}-*").
  cluster_name = "${var.project}-${var.environment}"
}
