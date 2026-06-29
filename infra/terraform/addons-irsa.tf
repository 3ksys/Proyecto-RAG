################################################################################
# IRSA de los add-ons del cluster (Fase C, B8).
#
# Roles IAM para los add-ons que se instalan por Helm en la fase de add-ons. El
# header de modules/iam ya lo anticipa: el IRSA del ALB Controller NO va en iam/
# (que es para los roles de la app), se crea acá con la policy oficial del propio
# controller. Se usan los PRESETS del sub-módulo oficial terraform-aws-modules/iam:
# así la policy del ALB Controller (~200 líneas de JSON que cambian entre versiones
# del controller) la mantiene upstream, no este repo.
#
# Pin EXACTO (= estrategia del módulo eks, ver modules/eks/main.tf): congela el
# sub-módulo y evita que sus patches suban el piso del provider aws y desincronicen
# el lock. v6.6.1 exige aws >= 6.28 → compatible con el lock (6.52.0): no hay drift.
#
# El ServiceAccount lo crea el chart/Helm de cada add-on (nombres estándar de cada
# chart), anotado con eks.amazonaws.com/role-arn = <output de acá>.
#
# External Secrets NO va acá: su rol ya lo crea modules/iam (external_secrets_role_arn).
################################################################################

# AWS Load Balancer Controller → crea el ALB a partir del Ingress (usa los tags
# kubernetes.io/role/* del P1 en las subnets, ver network-tags.tf). SA estándar
# del chart eks/aws-load-balancer-controller: kube-system/aws-load-balancer-controller.
module "alb_controller_irsa" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-role-for-service-accounts"
  version = "6.6.1"

  # use_name_prefix=false: nombre EXACTO sin sufijo aleatorio. El ARN del rol se
  # referencia tal cual en infra/addons/alb-controller-values.yaml (annotation IRSA del SA);
  # un sufijo hash haría ese ARN impredecible y desincronizaría el value.
  name                                   = "${local.cluster_name}-alb-controller-irsa"
  use_name_prefix                        = false
  attach_load_balancer_controller_policy = true

  oidc_providers = {
    main = {
      provider_arn               = module.eks.oidc_provider_arn
      namespace_service_accounts = ["kube-system:aws-load-balancer-controller"]
    }
  }
}

# aws-ebs-csi-driver → PVCs (StorageClass gp3). SA estándar del chart
# aws-ebs-csi-driver: kube-system/ebs-csi-controller-sa.
module "ebs_csi_irsa" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-role-for-service-accounts"
  version = "6.6.1"

  # use_name_prefix=false: nombre EXACTO sin sufijo (ver nota en alb_controller_irsa).
  name                  = "${local.cluster_name}-ebs-csi-irsa"
  use_name_prefix       = false
  attach_ebs_csi_policy = true

  oidc_providers = {
    main = {
      provider_arn               = module.eks.oidc_provider_arn
      namespace_service_accounts = ["kube-system:ebs-csi-controller-sa"]
    }
  }
}
