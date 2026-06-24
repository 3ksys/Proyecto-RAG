# Provider AWS del stack mobeats-kb. default_tags se aplican a TODO recurso
# (misma idea que vpcs-main: Project + Environment). Ver ADR-037.
provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
      Stack       = "mobeats-kb"
    }
  }
}
