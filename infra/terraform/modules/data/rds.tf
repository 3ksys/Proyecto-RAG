#############################################################
# RDS PostgreSQL + pgvector (módulo oficial)                #
# pgvector se habilita con CREATE EXTENSION vector en la     #
# migración Alembic POST-apply (no en Terraform; no usa      #
# shared_preload_libraries).                                 #
#############################################################

module "rds" {
  source  = "terraform-aws-modules/rds/aws"
  # Pin exacto (era ~> 6.0): congela el módulo para evitar drift de constraints. Subir a mano.
  version = "6.13.1"

  identifier = "${local.name_prefix}-postgres"

  engine               = "postgres"
  engine_version       = var.rds_engine_version
  family               = "postgres16"
  major_engine_version = "16"
  instance_class       = var.rds_instance_class

  allocated_storage     = var.rds_allocated_storage
  max_allocated_storage = var.rds_max_allocated_storage
  storage_type          = "gp3"
  storage_encrypted     = true

  db_name  = "mobeats_kb"
  username = "mobeats_kb"

  # RDS crea y ROTA la password en Secrets Manager; NUNCA toca el tfstate.
  # OJO operativo (bloqueante de DEPLOY): la rotación es cada 7 días por default →
  # el backend necesita un reloader (stakater/Reloader) o reconexión, o conexiones
  # rotas cada 7 días. Resolver en la fase de deploy. Ver ADR-037 / pendientes.
  manage_master_user_password = true

  multi_az = local.multi_az

  create_db_subnet_group = true
  subnet_ids             = var.private_subnets
  vpc_security_group_ids = [var.rds_security_group_id]

  # Parameter group propio (vacío). pgvector NO requiere parámetros; queda como hook
  # para tunear work_mem/maintenance_work_mem en builds de índices HNSW si hace falta.
  create_db_parameter_group = true
  parameters                = []

  backup_retention_period    = 7
  deletion_protection        = local.deletion_protection
  skip_final_snapshot        = local.skip_final_snapshot
  auto_minor_version_upgrade = true

  tags = var.tags
}
