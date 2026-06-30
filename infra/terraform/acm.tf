################################################################################
# TLS (ACM) + validación DNS (Route53) — wildcard *.<zona> para el ALB HTTPS.
#
# La hosted zone (var.dns_zone_name, ej. tekiio.mobeats.io) vive en Route53 EN ESTA
# cuenta, así que la validación del cert es AUTOMÁTICA: terraform crea el CNAME de
# validación en Route53 y aws_acm_certificate_validation BLOQUEA el apply hasta ISSUED.
# (Reemplaza el flujo anterior de DNS externo + validación manual.)
#
# Cert REGIONAL en us-east-1 (misma región del ALB). El wildcard *.<zona> cubre el
# frontend (rag-kb-dev.<zona>) y el api (api-rag-kb-dev.<zona>) con UN solo certificado.
# Cognito exige callback HTTPS para cualquier host que no sea localhost → el frontend
# deployado necesita TLS en el ALB.
#
# Gateado por dns_zone_name != "" (entornos sin dominio no crean nada).
################################################################################

data "aws_route53_zone" "main" {
  count        = var.dns_zone_name != "" ? 1 : 0
  name         = var.dns_zone_name
  private_zone = false
}

resource "aws_acm_certificate" "frontend" {
  count = var.dns_zone_name != "" ? 1 : 0

  domain_name       = "*.${var.dns_zone_name}"
  validation_method = "DNS"

  lifecycle {
    create_before_destroy = true
  }

  tags = {
    Name = "${var.project}-${var.environment}-wildcard"
  }
}

# Registros CNAME de validación en Route53 (automático — un registro por SAN del cert).
resource "aws_route53_record" "cert_validation" {
  for_each = var.dns_zone_name == "" ? {} : {
    for o in aws_acm_certificate.frontend[0].domain_validation_options : o.domain_name => {
      name  = o.resource_record_name
      type  = o.resource_record_type
      value = o.resource_record_value
    }
  }

  zone_id         = data.aws_route53_zone.main[0].zone_id
  name            = each.value.name
  type            = each.value.type
  records         = [each.value.value]
  ttl             = 60
  allow_overwrite = true
}

# Bloquea el apply hasta que ACM valide el cert (estado ISSUED).
resource "aws_acm_certificate_validation" "frontend" {
  count = var.dns_zone_name != "" ? 1 : 0

  certificate_arn         = aws_acm_certificate.frontend[0].arn
  validation_record_fqdns = [for r in aws_route53_record.cert_validation : r.fqdn]
}
