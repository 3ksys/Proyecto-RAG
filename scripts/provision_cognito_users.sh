#!/usr/bin/env bash
#
# provision_cognito_users.sh — alta de usuarios de Cognito para el RAG (Mobeats KB).
#
# Crea un usuario Cognito POR PERSONA con los custom attributes que el backend exige
# (org_id / project_ids / roles_json) y le manda un email de invitación con password
# temporal. En el primer login (hosted UI de Cognito) se le exige cambiar la contraseña.
#
# Modelo: usuarios INDIVIDUALES (auditoría por persona), rol genérico configurable
# (default: viewer = read-only, alcanza para consultar el chat).
# Ver docs/setup/auth-access.md para el modelo de auth completo y el menú de roles.
#
# USO:
#   ./provision_cognito_users.sh persona1@tekiio.com persona2@tekiio.com
#   ./provision_cognito_users.sh --role analyst --file emails.txt
#   ./provision_cognito_users.sh --dry-run persona@tekiio.com
#
# FLAGS:
#   --role ROLE          viewer (default) | analyst | qa | project_manager | org_admin
#   --file PATH          archivo con un email por línea (además de/o en vez de los args)
#   --pool-id ID         Cognito user pool id       (default: $POOL_ID o us-east-1_D5LYBnwE9)
#   --org-id UUID        org del tenant             (default: $ORG_ID o ...0000a1)
#   --project-ids CSV    project(s), CSV de UUIDs   (default: $PROJECT_IDS o ...0000b1)
#   --region REGION      región AWS                 (default: $AWS_REGION o us-east-1)
#   --dry-run            muestra lo que haría, sin crear nada
#   -h | --help          esta ayuda
#
# Requiere: aws cli con permiso cognito-idp:AdminCreateUser sobre el pool.
# Correr en CloudShell (o donde tengas credenciales del entorno).

set -euo pipefail

# --- Config (overrideable por env o flags) ----------------------------------
POOL_ID="${POOL_ID:-us-east-1_D5LYBnwE9}"
REGION="${AWS_REGION:-us-east-1}"
# Defaults = tenant REAL de Tekiio en dev (donde están ingestados los docs). Overridé con
# --org-id / --project-ids para otro tenant.
ORG_ID="${ORG_ID:-455de1e7-eca1-41a6-8467-9086e1dae138}"
PROJECT_IDS="${PROJECT_IDS:-0a258514-bc4c-46f0-bee0-23e3b6d82755}"
ROLE="${ROLE:-viewer}"
DRY_RUN=0
EMAIL_FILE=""
VALID_ROLES=" viewer analyst qa project_manager org_admin "

usage() {
  sed -n '2,40{/^#/p}' "$0" | sed 's/^#\s\{0,1\}//'
  exit "${1:-0}"
}

# --- Parse args -------------------------------------------------------------
EMAILS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --role)        ROLE="$2"; shift 2 ;;
    --file)        EMAIL_FILE="$2"; shift 2 ;;
    --pool-id)     POOL_ID="$2"; shift 2 ;;
    --org-id)      ORG_ID="$2"; shift 2 ;;
    --project-ids) PROJECT_IDS="$2"; shift 2 ;;
    --region)      REGION="$2"; shift 2 ;;
    --dry-run)     DRY_RUN=1; shift ;;
    -h|--help)     usage 0 ;;
    -*)            echo "Flag desconocido: $1" >&2; usage 1 ;;
    *)             EMAILS+=("$1"); shift ;;
  esac
done

# emails desde archivo (uno por línea, ignora vacías y comentarios #)
if [ -n "$EMAIL_FILE" ]; then
  [ -f "$EMAIL_FILE" ] || { echo "No existe el archivo: $EMAIL_FILE" >&2; exit 1; }
  while IFS= read -r line; do
    line="${line// /}"
    case "$line" in ""|\#*) continue ;; esac
    EMAILS+=("$line")
  done < "$EMAIL_FILE"
fi

# --- Validaciones -----------------------------------------------------------
command -v aws >/dev/null 2>&1 || { echo "aws cli no está instalado / en PATH." >&2; exit 1; }
command -v jq >/dev/null 2>&1 || { echo "jq no está instalado / en PATH (CloudShell lo trae)." >&2; exit 1; }
case "$VALID_ROLES" in *" $ROLE "*) ;; *)
  echo "Rol inválido: '$ROLE'. Válidos:${VALID_ROLES}" >&2; exit 1 ;;
esac
[ "${#EMAILS[@]}" -gt 0 ] || { echo "No pasaste emails (args o --file)." >&2; usage 1; }

# --- roles_json = {"<pid>":"<role>", ...} para cada project en PROJECT_IDS ---
build_roles_json() {
  local json="{" first=1 pid
  IFS=',' read -ra _pids <<< "$PROJECT_IDS"
  for pid in "${_pids[@]}"; do
    pid="${pid// /}"
    [ -z "$pid" ] && continue
    [ "$first" -eq 0 ] && json+=","
    json+="\"$pid\":\"$ROLE\""
    first=0
  done
  json+="}"
  printf '%s' "$json"
}
ROLES_JSON="$(build_roles_json)"

echo "Pool:        $POOL_ID ($REGION)"
echo "org_id:      $ORG_ID"
echo "project_ids: $PROJECT_IDS"
echo "rol:         $ROLE   →   roles_json=$ROLES_JSON"
echo "usuarios:    ${#EMAILS[@]}"
[ "$DRY_RUN" -eq 1 ] && echo "(DRY RUN — no se crea nada)"
echo "----------------------------------------------------------------"

# --- Alta -------------------------------------------------------------------
created=0; skipped=0; failed=0
for EMAIL in "${EMAILS[@]}"; do
  if [ "$DRY_RUN" -eq 1 ]; then
    echo "  [dry-run] crearía: $EMAIL"
    continue
  fi
  # --user-attributes como JSON via jq: la sintaxis shorthand (Name=,Value=) se ROMPE con el
  # valor JSON de roles_json (llaves/comillas/comas). jq escapa todo correctamente.
  attrs=$(jq -nc \
    --arg email "$EMAIL" \
    --arg org "$ORG_ID" \
    --arg pids "$PROJECT_IDS" \
    --arg roles "$ROLES_JSON" \
    '[{Name:"email",Value:$email},
      {Name:"email_verified",Value:"true"},
      {Name:"custom:org_id",Value:$org},
      {Name:"custom:project_ids",Value:$pids},
      {Name:"custom:roles_json",Value:$roles}]')
  if err=$(aws cognito-idp admin-create-user \
      --region "$REGION" \
      --user-pool-id "$POOL_ID" \
      --username "$EMAIL" \
      --user-attributes "$attrs" \
      --desired-delivery-mediums EMAIL 2>&1); then
    echo "  ✓ creado:   $EMAIL"
    created=$((created + 1))
  else
    case "$err" in
      *UsernameExistsException*)
        echo "  · ya existe: $EMAIL (salteado — usá admin-update-user-attributes para cambiarle atributos)"
        skipped=$((skipped + 1)) ;;
      *)
        echo "  ✗ ERROR:    $EMAIL → $err" >&2
        failed=$((failed + 1)) ;;
    esac
  fi
done

echo "----------------------------------------------------------------"
echo "creados=$created  salteados=$skipped  errores=$failed"
echo "Cada usuario recibe un email con password temporal; la cambia en el primer login."
[ "$failed" -eq 0 ]
