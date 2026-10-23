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

  # Envío de invitaciones por SES (usuarios-invitacion-y-borrado, D8). DINÁMICO a
  # propósito: con `ses_identity_arn` vacía no hay NINGUNA instancia, y así se embarca.
  # Configurado, permite SOLO `ses:SendEmail` sobre la identidad (y el configuration
  # set, si hay) y SOLO con el remitente `ses_from_address`: sin la condición, un bug
  # podría mandar mail como cualquier identidad verificada de la cuenta.
  # `test_iam_ses_wiring.py` lo fija; la precondición de abajo rechaza identidad sin
  # remitente.
  dynamic "statement" {
    for_each = var.ses_identity_arn == "" ? [] : [1]

    content {
      sid       = "SesSendInvitation"
      effect    = "Allow"
      actions   = ["ses:SendEmail"]
      resources = compact([var.ses_identity_arn, var.ses_configuration_set_arn])

      condition {
        test     = "StringEquals"
        variable = "ses:FromAddress"
        values   = [var.ses_from_address]
      }
    }
  }
}

resource "aws_iam_role_policy" "backend" {
  name   = "${var.name_prefix}-backend"
  role   = aws_iam_role.backend.id
  policy = data.aws_iam_policy_document.backend.json

  lifecycle {
    precondition {
      condition     = var.ses_identity_arn == "" || var.ses_from_address != ""
      error_message = "ses_identity_arn está configurada y ses_from_address vacía: el permiso de SES quedaría condicionado a un remitente vacío. Completar ses_from_address (ver docs/setup/invitaciones-ses-runbook.md)."
    }
  }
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
# ALCANCE: sólo S3 (bucket raw) y OpenSearch. NADA de Bedrock. El `es:ESHttpDelete`
# que dropea el índice también lo tiene el backend, pero el Job se anota con ESTE rol,
# así que necesita el suyo.
#
# LA SUPERFICIE COMPLETA, OBSERVADA EJECUTANDO — NO DEDUCIDA DEL NOMBRE DEL MÉTODO
# --------------------------------------------------------------------------------
# El vaciado murió TRES veces contra el cluster real, una por permiso faltante, y cada
# muerte costó un pipeline. La causa común: el verbo HTTP que emite la librería no se
# deduce del nombre del método. `client.count()` parece una lectura y opensearch-py la
# manda por POST.
#
#   llamada del script      verbo y ruta observados      acción que IAM evalúa
#   ----------------------  ---------------------------  -----------------------
#   indices.exists          HEAD   /{index}              es:ESHttpHead
#   cat.count               GET    /_cat/count/{index}   es:ESHttpGet
#   indices.delete          DELETE /{index}              es:ESHttpDelete
#   list_object_versions    GET    /{bucket}?versions    s3:ListBucketVersions
#   delete_objects          POST   /{bucket}?delete      s3:DeleteObjectVersion
#
# Las cinco filas salen de una corrida instrumentada contra contenedores descartables
# (OpenSearch 2.13.0 + MinIO), y las fija
# `apps/backend/tests/integration/test_reset_dev_wipe.py`, que graba lo que sale por el
# transporte y lo contrasta contra ESTE archivo. Una llamada nueva falla ahí, no en el
# cluster.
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
    # EXCEDENTE CONOCIDO, y por qué sigue acá. De estas cuatro, el script sólo ejercita
    # `s3:DeleteObjectVersion`: nunca llama `get_object` ni `head_object`, y cada entrada
    # de su `delete_objects` lleva `VersionId`, así que la acción evaluada es la de
    # versión y no `s3:DeleteObject`. Un permiso de más sobre un rol destructivo es deuda
    # y hay que decirlo — pero quitarlo se decide con una corrida contra AWS real, no
    # contra MinIO: MinIO no evalúa IAM, así que un test verde acá no probaría nada, y
    # equivocarse cuesta otro pipeline. Se deja anotado en vez de recortado a ciegas.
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
    # `s3:ListBucket` es excedente por la misma medición: el script no llama
    # `list_objects_v2` en ningún camino. Mismo criterio que arriba para no recortarlo.
    actions   = ["s3:ListBucket", "s3:ListBucketVersions"]
    resources = [var.s3_bucket_arn]
  }

  statement {
    sid    = "OpenSearchDropIndex"
    effect = "Allow"
    # LOS TRES VERBOS QUE EL SCRIPT EMITE, NI UNO MÁS. `es:ESHttp*` autoriza por VERBO y
    # no por endpoint, así que agregar `es:ESHttpPost` para que ande `client.count()` le
    # daría al rol también `_bulk`, `_update_by_query`, `_delete_by_query` y
    # `{index}/_doc`, o sea ESCRIBIR en el índice. No es el mismo radio de daño que
    # `ESHttpDelete`: dropear el índice es ruidoso y se repara reingestando, mientras que
    # un write espurio deja el índice VIVO con contenido equivocado. Por eso el conteo se
    # movió a `_cat/count`, que es GET y ya estaba permitido.
    #
    # `test_the_reset_policy_grants_no_opensearch_verb_the_job_never_issues` falla si
    # alguien reabre el atajo.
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
