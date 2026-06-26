#############################################################
# Módulo eks — cluster EKS + node groups (app + ollama)     #
# Usa el módulo oficial terraform-aws-modules/eks v21.       #
# Nomenclatura v21 (sin prefijo cluster_). Ver ADR-037.      #
#                                                            #
# Baseline de seguridad que el módulo v21 aplica POR DEFAULT #
# (NO se desactiva): KMS secrets encryption                  #
# (cluster_encryption_config {resources=["secrets"]}),       #
# IMDSv2 enforced (metadata_options http_tokens=required),   #
# y el OIDC provider para IRSA (enable_irsa=true) cuyos       #
# outputs consume el módulo iam/.                             #
#############################################################

module "eks" {
  # Pin exacto (era ~> 21.0): congela el módulo y evita que sus patches nuevas suban el
  # piso del provider aws (>= 6.52.0) y desincronicen el lock. Subir de versión a mano.
  source  = "terraform-aws-modules/eks/aws"
  version = "21.24.0"

  name               = var.name
  kubernetes_version = var.kubernetes_version

  # Acceso al API server: PRIVADO. La operación (incl. el bootstrap manual) va por
  # SSM Session Manager / port-forward — el API server NO se expone a internet.
  endpoint_private_access      = true
  endpoint_public_access       = var.endpoint_public_access
  endpoint_public_access_cidrs = var.endpoint_public_access_cidrs

  # Auth moderna (access entries, default v21). enable_cluster_creator_admin_permissions
  # resuelve el bootstrap huevo-gallina: la identidad del 1er apply local queda admin.
  authentication_mode                      = "API"
  enable_cluster_creator_admin_permissions = true

  # Control plane logging explícito (coincide con el default del módulo).
  enabled_log_types = ["api", "audit", "authenticator"]

  # Red EXTERNA: control plane y nodos en subnets privadas (>= 2 AZ).
  vpc_id                   = var.vpc_id
  subnet_ids               = var.subnet_ids
  control_plane_subnet_ids = var.subnet_ids

  # Addons gestionados. vpc-cni y pod-identity-agent ANTES de que entren los nodos.
  # OJO: aws-ebs-csi-driver se DIFIERE a después de iam/ (necesita su IRSA role; sin él
  # los PVCs dinámicos fallan en silencio). Ver ADR-037 / orden eks -> iam -> addons.
  addons = {
    coredns                = {}
    kube-proxy             = {}
    vpc-cni                = { before_compute = true }
    eks-pod-identity-agent = { before_compute = true }
  }

  eks_managed_node_groups = {
    # api / worker / frontend + runners CI. Sin taint (cargas generales).
    app = {
      ami_type       = "AL2023_x86_64_STANDARD"
      instance_types = [var.app_instance_type]
      capacity_type  = "ON_DEMAND"

      min_size     = var.app_min_size
      desired_size = var.app_desired_size
      max_size     = var.app_max_size

      labels = { workload = "app" }

      # app-sg de security/: origen de los ingress de rds/redis/opensearch.
      # Es ADICIONAL al node-SG que crea el módulo (no lo reemplaza).
      vpc_security_group_ids = [var.app_security_group_id]
    }

    # Ollama embeddings (bge-m3, CPU) — APAGADO (scaled-to-zero) desde B8: los
    # embeddings van por Cohere en Amazon Bedrock a demanda, no por Ollama. El NG
    # queda definido (min=desired=0 en variables.tf) para poder revertir. Aislado por
    # taint; si se reactiva, los pods llevan toleration + nodeSelector (workload=ollama).
    ollama = {
      ami_type       = "AL2023_x86_64_STANDARD"
      instance_types = [var.ollama_instance_type]
      capacity_type  = "ON_DEMAND"

      min_size     = var.ollama_min_size
      desired_size = var.ollama_desired_size
      max_size     = var.ollama_max_size

      labels = { workload = "ollama" }
      taints = {
        dedicated = {
          key    = "dedicated"
          value  = "ollama"
          effect = "NO_SCHEDULE"
        }
      }

      vpc_security_group_ids = [var.app_security_group_id]
    }
  }

  tags = var.tags
}
