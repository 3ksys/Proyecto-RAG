#############################################################
# OpenSearch Service (RECURSO NATIVO — no hay módulo maduro) #
# Índice BM25 del retrieval híbrido. IAM/SigV4 (NO FGAC):    #
# sin master user ni password. El acceso lo controlan:       #
#  (1) la access policy IAM (principales de la cuenta),      #
#  (2) la identity policy del rol del backend (iam/),        #
#  (3) el SG opensearch (solo app-sg alcanza :443).          #
# NOTA: el adapter del backend debe firmar SigV4 + usar TLS  #
# (hoy está hardcodeado a sin-auth/sin-TLS) — pendiente de    #
# integración previo al deploy. Ver ADR-037.                 #
#############################################################

# Service-linked role para dominios OpenSearch en VPC. OPCIONAL: la mayoría de
# cuentas ya lo tienen (crearlo de nuevo falla). Activar solo si la cuenta no lo tiene.
resource "aws_iam_service_linked_role" "opensearch" {
  count            = var.create_opensearch_service_linked_role ? 1 : 0
  aws_service_name = "opensearchservice.amazonaws.com"
}

resource "aws_opensearch_domain" "this" {
  domain_name    = local.name_prefix
  engine_version = var.opensearch_engine_version

  # Multi-AZ derivado del entorno, igual que RDS (`rds.tf:35`). Antes estaba
  # HARDCODEADO en 1 nodo / zone awareness off, asi que un apply con
  # environment=prod habria levantado un buscador single-node sin failover, en
  # silencio, mientras la base SI iba Multi-AZ.
  #
  # El conteo va a 2 y no a 3 porque `tekiio-prod-vpc` tiene DOS AZs. Con 2 AZs
  # OpenSearch exige un numero PAR de instancias: 2 es el minimo valido.
  #
  # AVISO de cobertura: el SLA de 99,9% de AWS para OpenSearch exige 3 AZs y
  # masters dedicados. Con 2 AZs el dominio tiene failover real pero queda por
  # debajo de esa cobertura contractual. Es una decision de arquitectura
  # declarada, no un descuido.
  cluster_config {
    instance_type          = var.opensearch_instance_type
    instance_count         = local.multi_az ? 2 : 1
    zone_awareness_enabled = local.multi_az

    dynamic "zone_awareness_config" {
      for_each = local.multi_az ? [1] : []
      content {
        availability_zone_count = 2
      }
    }
  }

  ebs_options {
    ebs_enabled = true
    volume_type = "gp3"
    volume_size = var.opensearch_ebs_volume_size
  }

  # Las subnets DEBEN acompañar al zone awareness: con una sola subnet y
  # `zone_awareness_enabled = true` el apply falla. Single-node → una subnet;
  # Multi-AZ → una por zona.
  vpc_options {
    subnet_ids         = local.multi_az ? slice(var.private_subnets, 0, 2) : [var.private_subnets[0]]
    security_group_ids = [var.opensearch_security_group_id]
  }

  encrypt_at_rest {
    enabled = true
  }

  node_to_node_encryption {
    enabled = true
  }

  domain_endpoint_options {
    enforce_https       = true
    tls_security_policy = "Policy-Min-TLS-1-2-2019-07"
  }

  access_policies = data.aws_iam_policy_document.opensearch_access.json

  tags = var.tags

  depends_on = [aws_iam_service_linked_role.opensearch]
}

# Access policy: permite a los principales IAM de la cuenta (el control fino lo da
# la identity policy del rol del backend en iam/ + el SG). El dominio está en VPC,
# así que la red ya restringe quién llega al endpoint.
data "aws_iam_policy_document" "opensearch_access" {
  statement {
    effect = "Allow"

    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"]
    }

    actions   = ["es:ESHttp*"]
    resources = ["arn:aws:es:${var.region}:${data.aws_caller_identity.current.account_id}:domain/${local.name_prefix}/*"]
  }
}
