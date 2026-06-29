"""Cognito Pre-Token-Generation (V2_0) — inyecta los custom claims que el backend EXIGE.

El OIDCAuthAdapter (apps/backend/.../adapters/auth/oidc_adapter.py) valida el ID token y
exige, además de los claims OIDC estándar (sub/aud/iss/exp/jti), tres claims propios:

  - org_id      : string UUID (canonicalizable a 8-4-4-4-12). REQUERIDO — sin él, 401.
  - project_ids : ARRAY de strings UUID. El adapter envuelve un string suelto como 1 elemento
                  y castea cada elemento a ::uuid, así que un CSV ("uuid1,uuid2") rompería el
                  cast → 401. Por eso emitimos un ARRAY real (V2_0 lo permite).
  - roles_json  : STRING que contiene un JSON {project_id: role}. El adapter hace json.loads;
                  si llega como objeto/dict lo rechaza con "must be a JSON string" → 401.

Fuente de los valores: los custom attributes del usuario en Cognito
  custom:org_id        (string UUID)
  custom:project_ids   (CSV de UUIDs)
  custom:roles_json    (string JSON)

Esta Lambda SOLO transforma atributos → claims. NO toca la base de datos: sin VPC, sin RDS,
sin secretos (por eso el rol IAM lleva únicamente permisos de CloudWatch Logs). El motivo es
de diseño: leer los roles desde RDS sería un huevo-y-la-gallina (la RLS es FORCE y el master
de RDS no tiene BYPASSRLS → para leer el usuario que trae el org_id ya necesitarías el org_id).

Trigger: pre_token_generation_config con lambda_version = "V2_0".
Respuesta: response.claimsAndScopeOverrideDetails.idTokenGeneration.claimsToAddOrOverride.
"""

import json


def handler(event, _context):
    attrs = (event.get("request") or {}).get("userAttributes") or {}

    org_id = (attrs.get("custom:org_id") or "").strip()
    project_ids_csv = attrs.get("custom:project_ids") or ""
    roles_json = (attrs.get("custom:roles_json") or "").strip()

    # CSV "uuid1, uuid2" → ["uuid1", "uuid2"]: array real (el adapter castea cada uno a ::uuid).
    project_ids = [p.strip() for p in project_ids_csv.split(",") if p.strip()]

    claims = {}
    if org_id:
        claims["org_id"] = org_id            # escalar string
    if project_ids:
        claims["project_ids"] = project_ids  # array (V2_0)
    if roles_json:
        claims["roles_json"] = roles_json    # string JSON (NO objeto)

    event["response"] = {
        "claimsAndScopeOverrideDetails": {
            "idTokenGeneration": {
                "claimsToAddOrOverride": claims,
            },
        },
    }
    return event
