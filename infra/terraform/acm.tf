################################################################################
# Certificado TLS del frontend (ej. rag-kb-dev.mobeats.io) para el ALB HTTPS.
#
# Cognito exige callback HTTPS para CUALQUIER host que no sea localhost, así que el
# frontend deployado necesita TLS en el ALB. El cert es REGIONAL (us-east-1, la misma
# región del ALB).
#
# DNS EXTERNO: mobeats.io NO está en Route53 de esta cuenta → la validación es MANUAL.
# Terraform crea el cert en PENDING_VALIDATION y expone los CNAME de validación
# (output `frontend_cert_validation`). El operador los carga en el DNS de mobeats.io;
# ACM valida async → ISSUED. A propósito NO se usa `aws_acm_certificate_validation`:
# bloquearía el apply esperando un registro que se crea fuera de terraform.
#
# Gateado por `frontend_domain != ""` para no romper entornos sin dominio.
################################################################################
resource "aws_acm_certificate" "frontend" {
  count = var.frontend_domain != "" ? 1 : 0

  domain_name       = var.frontend_domain
  validation_method = "DNS"

  lifecycle {
    create_before_destroy = true
  }

  tags = {
    Name = "${var.project}-${var.environment}-frontend"
  }
}
