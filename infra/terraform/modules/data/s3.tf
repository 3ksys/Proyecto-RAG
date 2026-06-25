#############################################################
# S3 — bucket de documentos raw (módulo oficial)            #
# SSE-S3 (sin KMS, igual criterio que registry/). Block      #
# Public Access total. Versioning ON. Acceso solo por IRSA   #
# (rol del backend, módulo iam/).                            #
#############################################################

module "s3_raw" {
  # Pin exacto (era ~> 4.0): congela el módulo para evitar drift de constraints. Subir a mano.
  source  = "terraform-aws-modules/s3-bucket/aws"
  version = "4.11.0"

  bucket        = var.s3_bucket_name
  force_destroy = var.s3_force_destroy

  # Block Public Access — los 4 flags en true.
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true

  # ACLs deshabilitadas (ownership al bucket).
  control_object_ownership = true
  object_ownership         = "BucketOwnerEnforced"

  versioning = {
    enabled = true
  }

  server_side_encryption_configuration = {
    rule = {
      apply_server_side_encryption_by_default = {
        sse_algorithm = "AES256"
      }
    }
  }

  lifecycle_rule = [
    {
      id                                     = "abort-incomplete-multipart"
      enabled                                = true
      abort_incomplete_multipart_upload_days = 7
    },
    {
      id      = "expire-noncurrent-versions"
      enabled = true
      noncurrent_version_expiration = {
        days = 30
      }
    },
  ]

  tags = var.tags
}
