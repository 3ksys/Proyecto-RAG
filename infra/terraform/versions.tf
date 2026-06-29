# Stack mobeats-kb (RAG) — versiones pinneadas, alineadas a la convención de Tekiio
# (vpcs-main usa Terraform >= 1.14 y AWS provider >= 6.0). Ver ADR-037.
terraform {
  required_version = ">= 1.14.0"

  required_providers {
    aws = {
      source = "hashicorp/aws"
      # >= 6.42 lo EXIGE el módulo terraform-aws-modules/eks v21 (ADR-037 / verificado context7).
      version = ">= 6.42"
    }
    random = {
      source  = "hashicorp/random"
      version = ">= 3.0"
    }
    # Empaqueta el .py de la Pre-Token Lambda (modules/cognito) en un zip sin pip/layers.
    archive = {
      source  = "hashicorp/archive"
      version = ">= 2.0"
    }
  }
}
