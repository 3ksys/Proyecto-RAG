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
