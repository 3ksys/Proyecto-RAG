#############################################################
# Módulo security — Security Groups del RAG                 #
# app-sg = origen del trafico (se adjunta a los nodos EKS).  #
# Los SGs de datos solo aceptan ingress DESDE app-sg         #
# (SG-referencing, least-privilege). NO crea la VPC.         #
#                                                            #
# Los SGs de datos NO tienen egress: RDS/ElastiCache/OpenS.  #
# responden, no inician conexiones salientes (least-priv).   #
#############################################################

# Workloads del RAG (nodos EKS). Es la fuente de trafico hacia la capa de datos.
# Sin ingress propio: el trafico entrante a los nodos lo gestionan el node-SG del
# cluster (módulo eks) y el AWS Load Balancer Controller. Acá solo egress.
resource "aws_security_group" "app" {
  name        = "${var.name_prefix}-app-sg"
  description = "Workloads RAG nodos EKS. Origen trafico a datos"
  vpc_id      = var.vpc_id

  # Egress all NECESARIO: los nodos EKS salen a internet vía NAT (pull de imágenes
  # ECR, Bedrock, Secrets Manager, OS updates). Riesgo aceptado y acotado a los nodos.
  # trivy:ignore:AWS-0104
  egress {
    description = "Allow all outbound - nodes to internet via NAT (ECR, Bedrock, updates)"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${var.name_prefix}-app-sg" }
}

# RDS PostgreSQL+pgvector - ingress solo desde app-sg. Sin egress (no inicia salientes).
resource "aws_security_group" "rds" {
  name        = "${var.name_prefix}-rds-sg"
  description = "RDS PostgreSQL - ingress solo desde app-sg"
  vpc_id      = var.vpc_id

  ingress {
    description     = "PostgreSQL desde los workloads del RAG"
    from_port       = var.rds_port
    to_port         = var.rds_port
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }

  tags = { Name = "${var.name_prefix}-rds-sg" }
}

# ElastiCache Valkey - ingress solo desde app-sg. Sin egress.
resource "aws_security_group" "redis" {
  name        = "${var.name_prefix}-redis-sg"
  description = "ElastiCache Valkey - ingress solo desde app-sg"
  vpc_id      = var.vpc_id

  ingress {
    description     = "Redis Valkey desde los workloads del RAG"
    from_port       = var.redis_port
    to_port         = var.redis_port
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }

  tags = { Name = "${var.name_prefix}-redis-sg" }
}

# OpenSearch Service - ingress solo desde app-sg. Sin egress.
resource "aws_security_group" "opensearch" {
  name        = "${var.name_prefix}-opensearch-sg"
  description = "OpenSearch - ingress solo desde app-sg"
  vpc_id      = var.vpc_id

  ingress {
    description     = "HTTPS desde los workloads del RAG"
    from_port       = var.opensearch_port
    to_port         = var.opensearch_port
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }

  tags = { Name = "${var.name_prefix}-opensearch-sg" }
}
