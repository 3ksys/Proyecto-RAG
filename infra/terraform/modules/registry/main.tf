#############################################################
# Módulo registry (ECR)                                     #
# Crea un repo ECR por imagen. Naming: <name_prefix>/<img>  #
# (p. ej. mobeats-kb-staging/api) — coincide con            #
# image.repository/<img> del chart Helm.                    #
#############################################################

data "aws_caller_identity" "current" {}

resource "aws_ecr_repository" "this" {
  for_each = toset(var.repositories)

  name                 = "${var.name_prefix}/${each.value}"
  image_tag_mutability = var.image_tag_mutability
  force_delete         = var.force_delete

  image_scanning_configuration {
    scan_on_push = var.scan_on_push
  }

  # AES256 (cifrado gestionado por AWS). Cambiar a KMS si Seguridad exige CMK.
  encryption_configuration {
    encryption_type = "AES256"
  }
}

# Lifecycle: expira las untagged viejas y retiene solo las últimas N etiquetadas.
# Controla el costo de almacenamiento sin perder el historial reciente.
resource "aws_ecr_lifecycle_policy" "this" {
  for_each   = aws_ecr_repository.this
  repository = each.value.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Expirar imágenes sin tag tras ${var.untagged_expire_days} días"
        selection = {
          tagStatus   = "untagged"
          countType   = "sinceImagePushed"
          countUnit   = "days"
          countNumber = var.untagged_expire_days
        }
        action = { type = "expire" }
      },
      {
        rulePriority = 2
        description  = "Retener solo las últimas ${var.lifecycle_keep_last} imágenes"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = var.lifecycle_keep_last
        }
        action = { type = "expire" }
      },
    ]
  })
}
