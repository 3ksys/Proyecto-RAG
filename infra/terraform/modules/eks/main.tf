#############################################################
# Módulo eks — cluster EKS + node group app (sin Ollama)    #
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

  # NO caer nunca a extended support, que cuesta $0,60/h contra $0,10/h — 6x el
  # control plane, de ~$73 a ~$438/mes.
  #
  # Sin este bloque el modulo no lo emite (su variable tiene `default = null`) y
  # manda el default de la CUENTA, que es EXTENDED. Ese es el estado que tenia el
  # cluster de dev hasta hoy: la palanca que decide si el control plane cuesta 6x
  # no estaba gobernada por el IaC y no aparecia en ningun `terraform plan`.
  #
  # Con STANDARD, AWS se NIEGA a dejar el cluster caer a extended y fuerza el
  # upgrade en la fecha de corte. La contrapartida es deliberada: preferimos un
  # upgrade que AWS puede iniciar a una factura que se triplica en silencio. La
  # fecha de corte de cada version se consulta en EKS, no se escribe aca.
  upgrade_policy = {
    support_type = "STANDARD"
  }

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
      # ARM64 (Graviton): la imagen de la app la construye el runner arm64 de CI
      # (.gitlab/ci/build.yml, BuildKit sin --platform → arm64 nativo). El AMI y el
      # instance_type DEBEN ser arm64 o el contenedor da "exec format error" en runtime.
      # Graviton además es ~20% más barato. Los add-ons (EBS CSI/ALB/External Secrets)
      # son multi-arch → corren en arm64 sin cambios.
      ami_type       = "AL2023_ARM_64_STANDARD"
      instance_types = [var.app_instance_type]
      capacity_type  = "ON_DEMAND"

      min_size     = var.app_min_size
      desired_size = var.app_desired_size
      max_size     = var.app_max_size

      labels = { workload = "app" }

      # app-sg de security/: origen de los ingress de rds/redis/opensearch.
      # Es ADICIONAL al node-SG que crea el módulo (no lo reemplaza).
      vpc_security_group_ids = [var.app_security_group_id]

      # SSM Session Manager: registra el nodo en Systems Manager. Habilita el
      # port-forward al API server PRIVADO (AWS-StartPortForwardingSessionToRemoteHost)
      # para operar el cluster —add-ons de la Fase C, bootstrap— sin exponer el endpoint
      # a internet (ver header de este módulo: "operación por SSM"). AL2023 ya trae el
      # agent instalado; solo faltaba el permiso. Es un cambio del IAM role del node
      # group (NO recrea las instancias); el agent se registra solo a los pocos minutos.
      iam_role_additional_policies = {
        AmazonSSMManagedInstanceCore = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
      }
    }
    # Node group Ollama ELIMINADO (B8): los embeddings del RAG en AWS van por Amazon
    # Bedrock (Cohere Embed Multilingual v3) a demanda, no por Ollama self-hosted. El
    # módulo eks ignora desired_size (lo gestiona el autoscaler), así que un scaled-to-zero
    # no apagaba el nodo → se elimina el node group para no pagar el m6i.large. Reversible
    # vía git (este bloque está en el historial). Ver openspec/changes/bloque-8-deploy-aws.
  }

  tags = var.tags
}
