# Consumo READ-ONLY de la red base de Tekiio (stack vpcs) vía terraform_remote_state.
# El RAG NO crea VPC/subnets/NAT: las lee del state del stack vpcs. Ver ADR-037.
#
# El entorno del RAG coincide 1:1 con el workspace de vpcs (dev/prod), así que
# 'workspace' se deriva de terraform.workspace: al hacer `terraform workspace select dev`
# el RAG consume la red del workspace 'dev' de vpcs. Con backend S3 + workspaces, el
# state real vive bajo env:/<workspace>/<key>. 'encrypt' NO se incluye acá: en un data
# source de remote_state se ignora (solo aplica al backend de escritura, en backend.tf).
# VERIFICADO en S3: el state vive en env:/dev/terraform-vpcs/terraform.tfstate — confirma
# vpcs_state_bucket + vpcs_state_key + el workspace 'dev' (= terraform.workspace).
data "terraform_remote_state" "vpcs" {
  backend = "s3"

  config = {
    bucket = var.vpcs_state_bucket
    key    = var.vpcs_state_key
    region = var.region
  }

  workspace = terraform.workspace
}

# Contrato de outputs de vpcs VERIFICADO contra su outputs.tf real:
#   vpc_id (string), vpc_cidr_block (string), private_subnets (list), public_subnets (list),
#   web_security_group_id (string).
# El RAG consume vpc_id + private_subnets (abajo). private_subnets se usa tanto para EKS
# como para los subnet groups de RDS/cache/OpenSearch → el contrato actual ALCANZA (no
# hacen falta app_subnets/data_subnets separados). El resto queda disponible si se necesita.
locals {
  vpc_id          = data.terraform_remote_state.vpcs.outputs.vpc_id
  private_subnets = data.terraform_remote_state.vpcs.outputs.private_subnets
  public_subnets  = data.terraform_remote_state.vpcs.outputs.public_subnets

  # Naming derivado (mismo patrón que vpcs-main: <project>-<environment>-*).
  cluster_name = "${var.project}-${var.environment}"

  # Disponibles en el remote_state cuando se necesiten (hoy sin uso → se omiten
  # para no dejar locals muertos): vpc_cidr_block, web_security_group_id.
  # public_subnets se consume en network-tags.tf (tags k8s del ALB, B8).
}
