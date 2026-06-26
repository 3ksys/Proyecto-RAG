################################################################################
# Tags de Kubernetes en las subnets de la red compartida (stack vpcs de Tekiio).
#
# El AWS Load Balancer Controller (Fase E del deploy) auto-descubre las subnets por
# estos tags para crear el ALB del Ingress. Sin ellos, el Ingress queda colgado (P1).
#
# La red es de Tekiio y este stack la consume READ-ONLY (remote-state.tf), así que NO
# se usa `aws_subnet` (tomaría ownership de un recurso ajeno) sino `aws_ec2_tag`: agrega
# UN tag puntual a un recurso que NO gestionamos, sin reclamar el recurso completo. Es
# idempotente y auto-reparable: si algo externo borra un tag, el próximo apply lo repone.
#
# Convención (doc del LB Controller + b8-network-design.md §3.1):
#   públicas → kubernetes.io/role/elb=1           (ALB internet-facing, p. ej. el frontend)
#   privadas → kubernetes.io/role/internal-elb=1  (ALB internal)
#   todas    → kubernetes.io/cluster/<cluster>=shared
#              'shared' (NO 'owned'): la VPC es compartida con otras apps; el cluster NO es
#              dueño de las subnets y NO debe poder disponer de ellas.
#
# Coexiste con el stack vpcs siempre que vpcs NO declare estos tags k8s por su lado (no lo
# hace: son tags del cluster del RAG, no de la red base — que es estable y multi-app).
################################################################################

# Subnets públicas → ALB internet-facing.
resource "aws_ec2_tag" "subnet_role_elb" {
  for_each    = toset(local.public_subnets)
  resource_id = each.value
  key         = "kubernetes.io/role/elb"
  value       = "1"
}

# Subnets privadas (donde corren los nodos EKS) → ALB internal.
resource "aws_ec2_tag" "subnet_role_internal_elb" {
  for_each    = toset(local.private_subnets)
  resource_id = each.value
  key         = "kubernetes.io/role/internal-elb"
  value       = "1"
}

# Todas las subnets que toca el cluster → cluster tag (shared, VPC compartida).
resource "aws_ec2_tag" "subnet_cluster" {
  for_each    = toset(concat(local.public_subnets, local.private_subnets))
  resource_id = each.value
  key         = "kubernetes.io/cluster/${local.cluster_name}"
  value       = "shared"
}
