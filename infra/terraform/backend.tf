# Backend del stack mobeats-kb (RAG). State en el bucket COMPARTIDO de Tekiio,
# con KEY PROPIA por stack. Entornos por WORKSPACE (staging/prod): Terraform
# guarda el state real bajo el prefijo env:/<workspace>/terraform-mobeats-kb/...
# Lock NATIVO de S3 (use_lockfile), SIN DynamoDB — convención de Tekiio. Ver ADR-037.
#
# Bootstrap: el bucket "tekiio-terraform-state" lo provee/gestiona DevOps (Fede);
# este stack NO lo crea (evita el huevo-gallina del backend).
terraform {
  backend "s3" {
    bucket       = "tekiio-terraform-state"
    key          = "terraform-mobeats-kb/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
