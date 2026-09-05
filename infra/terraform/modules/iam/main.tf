#############################################################
# Módulo iam — Roles IRSA del RAG                           #
# 2 roles: backend (S3 + Bedrock + OpenSearch) y External    #
# Secrets (Secrets Manager). El IRSA del AWS Load Balancer   #
# Controller se crea en la fase de add-ons (Fase 5), con la   #
# policy oficial del propio controller — NO va acá.          #
#                                                            #
# Los SA los crea el chart, anotados con:                    #
#   eks.amazonaws.com/role-arn = <output del rol>            #
#############################################################

data "aws_caller_identity" "current" {}

locals {
  # El sub/aud del OIDC se referencian sin el https://.
  oidc_host = replace(var.oidc_provider_url, "https://", "")

  # Bedrock: si no se pasan ARNs, se permite invocar foundation-models + inference-profiles.
  # OJO cross-region inference (CRIS): los inference profiles `us.anthropic.*` rutean la
  # invocación a CUALQUIERA de las regiones US (us-east-1/us-east-2/us-west-2), así que
  # InvokeModel necesita los foundation-model de las 3 — no solo la del cluster — o da
  # AccessDenied cuando el profile rutea fuera de var.region. El inference-profile en sí
  # vive/se invoca en la región del cluster (var.region).
  bedrock_resources = length(var.bedrock_model_arns) > 0 ? var.bedrock_model_arns : [
    "arn:aws:bedrock:us-east-1::foundation-model/*",
    "arn:aws:bedrock:us-east-2::foundation-model/*",
    "arn:aws:bedrock:us-west-2::foundation-model/*",
    "arn:aws:bedrock:${var.region}:${data.aws_caller_identity.current.account_id}:inference-profile/*",
  ]
}

# ---------------------------------------------------------------------------
# Rol del BACKEND (api/worker): S3 + Bedrock + OpenSearch (SigV4)
# ---------------------------------------------------------------------------
data "aws_iam_policy_document" "backend_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [var.oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:sub"
      values   = ["system:serviceaccount:${var.app_namespace}:${var.backend_service_account}"]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:aud"
      values   = ["sts.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "backend" {
  name               = "${var.name_prefix}-backend-irsa"
  assume_role_policy = data.aws_iam_policy_document.backend_assume.json
  tags               = var.tags
}

data "aws_iam_policy_document" "backend" {
  statement {
    sid       = "S3RawObjects"
    effect    = "Allow"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${var.s3_bucket_arn}/*"]
  }

  statement {
    sid       = "S3RawList"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [var.s3_bucket_arn]
  }

  statement {
    sid       = "BedrockInvoke"
    effect    = "Allow"
    actions   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    resources = local.bedrock_resources
  }

  statement {
    sid       = "OpenSearchHttp"
    effect    = "Allow"
    actions   = ["es:ESHttpGet", "es:ESHttpPost", "es:ESHttpPut", "es:ESHttpDelete", "es:ESHttpHead"]
    resources = ["${var.opensearch_domain_arn}/*"]
  }
}

resource "aws_iam_role_policy" "backend" {
  name   = "${var.name_prefix}-backend"
  role   = aws_iam_role.backend.id
  policy = data.aws_iam_policy_document.backend.json
}

# ---------------------------------------------------------------------------
# Rol del JOB DE VACIADO DE DEV (reset:dev-wipe). SEPARADO DEL BACKEND.
#
# POR QUÉ NO SE LE AGREGAN ESTOS PERMISOS AL ROL DEL BACKEND
# ----------------------------------------------------------
# El bucket raw tiene VERSIONING (modules/data/s3.tf). En un bucket versionado,
# `s3:DeleteObject` sólo escribe un delete marker: la versión anterior queda. Para
# vaciarlo de verdad hacen falta `s3:DeleteObjectVersion` y `s3:ListBucketVersions`,
# que el rol del backend NO tiene — y NO debe tener.
#
# Eso no es un descuido del rol del backend: es una garantía a nivel IAM de la que
# depende un requirement vivo. `source-duplicate-detection`
# §raw-s3-anterior-se-conserva-siempre dice que una sobrescritura MUST NOT purgar el
# objeto anterior, apoyándose en la "regla de oro" del PRD §4.3 (los originales se
# conservan y la reingesta es siempre posible). Hoy, aunque un bug de la app
# intentara borrar una versión, IAM lo rechaza. Darle `DeleteObjectVersion` al
# backend eliminaría ese respaldo para toda la aplicación, a cambio de habilitar un
# Job que corre a mano un par de veces por año.
#
# Es el mismo criterio con el que este stack ya separa `mobeats_app` (NOBYPASSRLS),
# `mobeats_identity` y `mobeats_reconciler`: la capacidad destructiva vive en una
# identidad propia, y quien la usa tiene que pedirla explícitamente.
#
# ALCANCE: sólo S3, y sólo el bucket raw. NADA de Bedrock. OpenSearch tampoco hace
# falta acá — el `es:ESHttpDelete` que dropea el índice ya lo tiene el backend, y el
# Job de vaciado se anota con ESTE rol, así que se le concede el mínimo de OpenSearch
# que necesita: borrar el índice y consultarlo.
# ---------------------------------------------------------------------------
data "aws_iam_policy_document" "reset_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [var.oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:sub"
      values   = ["system:serviceaccount:${var.app_namespace}:${var.reset_service_account}"]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:aud"
      values   = ["sts.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "reset" {
  name               = "${var.name_prefix}-reset-irsa"
  assume_role_policy = data.aws_iam_policy_document.reset_assume.json
  tags               = var.tags
}

data "aws_iam_policy_document" "reset" {
  statement {
    sid    = "S3RawPurgeVersions"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:GetObjectVersion",
      "s3:DeleteObject",
      # LA razón por la que este rol existe: sin esto el purgado deja los bytes.
      "s3:DeleteObjectVersion",
    ]
    resources = ["${var.s3_bucket_arn}/*"]
  }

  statement {
    sid    = "S3RawListVersions"
    effect = "Allow"
    # `list_object_versions` exige ListBucketVersions; ListBucket NO alcanza y el
    # síntoma es un AccessDenied a mitad del vaciado, con Postgres ya truncado si
    # el orden fuera otro (por eso S3 va ANTES que Postgres).
    actions   = ["s3:ListBucket", "s3:ListBucketVersions"]
    resources = [var.s3_bucket_arn]
  }

  statement {
    sid       = "OpenSearchDropIndex"
    effect    = "Allow"
    actions   = ["es:ESHttpGet", "es:ESHttpHead", "es:ESHttpDelete"]
    resources = ["${var.opensearch_domain_arn}/*"]
  }
}

resource "aws_iam_role_policy" "reset" {
  name   = "${var.name_prefix}-reset"
  role   = aws_iam_role.reset.id
  policy = data.aws_iam_policy_document.reset.json
}

# ---------------------------------------------------------------------------
# Rol del EXTERNAL SECRETS OPERATOR: leer los secrets de Secrets Manager
# ---------------------------------------------------------------------------
data "aws_iam_policy_document" "eso_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [var.oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:sub"
      values   = ["system:serviceaccount:${var.external_secrets_namespace}:${var.external_secrets_service_account}"]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:aud"
      values   = ["sts.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "external_secrets" {
  name               = "${var.name_prefix}-external-secrets-irsa"
  assume_role_policy = data.aws_iam_policy_document.eso_assume.json
  tags               = var.tags
}

data "aws_iam_policy_document" "external_secrets" {
  statement {
    sid       = "ReadSecrets"
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
    resources = var.secret_arns
  }
}

resource "aws_iam_role_policy" "external_secrets" {
  name   = "${var.name_prefix}-external-secrets"
  role   = aws_iam_role.external_secrets.id
  policy = data.aws_iam_policy_document.external_secrets.json
}
