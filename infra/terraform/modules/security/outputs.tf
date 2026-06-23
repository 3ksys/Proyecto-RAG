#############################################################
# Módulo security — outputs                                 #
# app_security_group_id  -> lo adjunta el módulo eks a los nodos.
# *_security_group_id     -> los usa el módulo data en cada servicio.
#############################################################

output "app_security_group_id" {
  description = "SG de los workloads del RAG (a adjuntar a los node groups de EKS)."
  value       = aws_security_group.app.id
}

output "rds_security_group_id" {
  description = "SG para RDS PostgreSQL."
  value       = aws_security_group.rds.id
}

output "redis_security_group_id" {
  description = "SG para ElastiCache (Valkey)."
  value       = aws_security_group.redis.id
}

output "opensearch_security_group_id" {
  description = "SG para OpenSearch."
  value       = aws_security_group.opensearch.id
}
