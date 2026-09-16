"""Probe de lectura real de una Unidad compartida de Drive vía Workload Identity Federation.

Fase 4 de docs/setup/service-account-drive-unidad-compartida.md. Prueba la cadena COMPLETA sin
ninguna clave: identidad IRSA del pod → STS de Google → impersonación de la service account de
Tekiio → Drive API. Si esto lista el documento de prueba, la credencial de producción funciona.

CORRE DENTRO DE UN POD DEL CLUSTER, nunca desde una laptop: la identidad sale del rol de IRSA
(`mobeats-kb-dev-backend-irsa`) que solo existe ahí. Desde AWS CloudShell:

    apps/backend/scripts/kubectl-dev.sh exec -i -n mobeats-kb-dev deploy/mobeats-kb-api -c api -- \\
        env WIF_POOL=mobeats-kb WIF_PROVIDER=mobeats-aws DRIVE_ID=0AF-PV7h2uHOtUk9PVA python - \\
        < apps/backend/scripts/drive_read_probe.py

    (`-n mobeats-kb-dev` es obligatorio: el KUBECONFIG aislado de kubectl-dev.sh cae en `default`
     y kubectl responde "deployments.apps mobeats-kb-api not found". `kubectl exec` no tiene flag
     --env: las variables se inyectan con `env VAR=... python -` dentro del contenedor. El archivo
     viaja por stdin, así que no hace falta copiarlo al pod.)

POR QUÉ NO ALCANZA CON `GOOGLE_APPLICATION_CREDENTIALS=cred-config.json`: el proveedor AWS nativo
de google-auth toma credenciales de variables estáticas (AWS_ACCESS_KEY_ID...) o del IMDS de EC2.
En un pod con IRSA no hay ninguna de las dos: hay AWS_WEB_IDENTITY_TOKEN_FILE + AWS_ROLE_ARN, que
google-auth no intercambia solo. boto3 SÍ lo hace (AssumeRoleWithWebIdentity), así que se lo
enchufamos a google-auth con un AwsSecurityCredentialsSupplier (google-auth >= 2.29; la imagen
lleva 2.53.0, verificado).

ENV:
    WIF_POOL             id del Workload Identity Pool que creó Tekiio (ej. mobeats-kb)
    WIF_PROVIDER         id del proveedor AWS dentro del pool (ej. mobeats-aws)
    DRIVE_ID             id de la Unidad compartida de prueba (empieza con 0A; sale de la URL)
    GCP_PROJECT_NUMBER   default 645833847673 (proyecto account-unidad-compartida de Tekiio)
    DRIVE_SA_EMAIL       default kb-drive-reader@account-unidad-compartida.iam.gserviceaccount.com
    AWS_REGION           lo inyecta IRSA; fallback us-east-1

Sin dependencias nuevas: boto3, google-auth, requests y httpx ya están en la imagen del backend.
"""

from __future__ import annotations

import os
import sys

import boto3
import httpx
from google.auth import aws
from google.auth import exceptions as gauth_exceptions
from google.auth.transport.requests import Request

DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
DRIVE_API = "https://www.googleapis.com/drive/v3"


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if not value:
        sys.exit(f"[probe] falta la variable {name}")
    return value


class Boto3Supplier(aws.AwsSecurityCredentialsSupplier):
    """Entrega a google-auth las credenciales de AWS que boto3 resolvió (IRSA incluido)."""

    def get_aws_security_credentials(self, context, request):  # noqa: ANN001 — firma de google-auth
        creds = boto3.Session().get_credentials()
        if creds is None:
            raise RuntimeError("boto3 no resolvió credenciales de AWS — ¿el pod tiene IRSA?")
        frozen = creds.get_frozen_credentials()
        return aws.AwsSecurityCredentials(frozen.access_key, frozen.secret_key, frozen.token)

    def get_aws_region(self, context, request):  # noqa: ANN001
        return os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-east-1"


def main() -> int:
    pool = env("WIF_POOL")
    provider = env("WIF_PROVIDER")
    drive_id = env("DRIVE_ID")
    project_number = env("GCP_PROJECT_NUMBER", "645833847673")
    sa_email = env(
        "DRIVE_SA_EMAIL", "kb-drive-reader@account-unidad-compartida.iam.gserviceaccount.com"
    )

    # --- 1. Quién soy en AWS. Es lo que Google va a ver del otro lado del intercambio. ---------
    identity = boto3.client("sts").get_caller_identity()
    sts_arn: str = identity["Arn"]
    print(f"[1/4] identidad AWS del pod : {sts_arn}")
    # Con el mapping recomendado por Google —attribute.aws_role=assertion.arn.extract(
    # 'assumed-role/{role_name}/')— el atributo vale SOLO el nombre del rol, no el ARN.
    # arn:aws:sts::828876761290:assumed-role/mobeats-kb-dev-backend-irsa/<sesión> → el rol.
    role_name = (
        sts_arn.split("assumed-role/", 1)[1].split("/", 1)[0]
        if "assumed-role/" in sts_arn
        else sts_arn
    )
    member = (
        f"principalSet://iam.googleapis.com/projects/{project_number}/locations/global/"
        f"workloadIdentityPools/{pool}/attribute.aws_role/{role_name}"
    )
    print("      con el mapping recomendado por Google, el binding de Tekiio debe contener")
    print(f"      EXACTAMENTE este member:\n      {member}")
    print("      (si usaron otro mapping, el valor de attribute.aws_role cambia: comparar con")
    print("       la salida de `gcloud iam workload-identity-pools providers describe`)")

    # --- 2. Intercambio IRSA → Google STS → impersonación de la SA de Tekiio. Sin claves. -------
    creds = aws.Credentials(
        audience=(
            f"//iam.googleapis.com/projects/{project_number}/locations/global/"
            f"workloadIdentityPools/{pool}/providers/{provider}"
        ),
        # S106 es un falso positivo: son un URN y una URL públicos del protocolo, no secretos.
        subject_token_type="urn:ietf:params:aws:token-type:aws4_request",  # noqa: S106
        token_url="https://sts.googleapis.com/v1/token",  # noqa: S106
        service_account_impersonation_url=(
            f"https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/"
            f"{sa_email}:generateAccessToken"
        ),
        aws_security_credentials_supplier=Boto3Supplier(),
        scopes=[DRIVE_SCOPE],
    )
    try:
        creds.refresh(Request())
    except gauth_exceptions.RefreshError as exc:
        text = str(exc)
        print(f"[2/4] FALLÓ el intercambio de identidad: {text[:500]}")
        # El intercambio tiene DOS saltos y el texto del error dice en cuál se cortó:
        #   1) AWS → STS de Google (token federado)      → falla sin mencionar iamcredentials
        #   2) token federado → impersonar la SA         → "Unable to acquire impersonated
        #      credentials", vía iamcredentials.googleapis.com
        if "iamcredentials.googleapis.com" in text and "SERVICE_DISABLED" in text:
            print("      El salto AWS → Google FUNCIONÓ: pool, proveedor y mapping están bien.")
            print("      Falló la impersonación porque la IAM Service Account Credentials API está")
            print("      DESHABILITADA en el proyecto de Tekiio. Fix (admin de Cloud de Tekiio):")
            print("        gcloud services enable iamcredentials.googleapis.com \\")
            print(f"          --project={project_number}")
            print("      Google avisa que puede tardar unos minutos en propagar; reintentar igual.")
        elif "impersonated" in text or "iamcredentials.googleapis.com" in text:
            print("      El salto AWS → Google FUNCIONÓ. Falló la impersonación: el binding")
            print("      roles/iam.workloadIdentityUser de la SA no matchea el member de [1/4].")
            print("      Comparar con `gcloud iam service-accounts get-iam-policy <SA>`.")
        else:
            print(
                "      Falló el PRIMER salto (AWS → Google): PROJECT_NUMBER, pool o provider mal,"
            )
            print("      o el mapping del proveedor no define attribute.aws_role.")
        return 2
    print(f"[2/4] token de Google obtenido, impersonando {sa_email}")

    headers = {"Authorization": f"Bearer {creds.token}"}
    with httpx.Client(timeout=30.0, headers=headers) as http:
        # --- 3. ¿La SA es miembro de la unidad? drives.get responde con el nombre si lo es. -----
        r = http.get(f"{DRIVE_API}/drives/{drive_id}")
        if r.status_code != 200:
            print(f"[3/4] drives.get → HTTP {r.status_code}: {r.text[:300]}")
            if r.status_code == 404:
                print("      DRIVE_ID incorrecto, o la SA no ve esa unidad (404 = no-acceso).")
            elif r.status_code == 403 and "accessNotConfigured" in r.text:
                print("      La Drive API no está habilitada en el proyecto (Fase 1.2).")
            elif r.status_code == 403:
                print("      La SA no es miembro de la unidad (Fase 2), o falta el scope readonly.")
            return 3
        print(f"[3/4] unidad compartida visible: «{r.json().get('name')}»")

        # --- 4. Listar contenido. Los tres flags de shared drives son obligatorios. -------------
        r = http.get(
            f"{DRIVE_API}/files",
            params={
                "corpora": "drive",
                "driveId": drive_id,
                "includeItemsFromAllDrives": "true",
                "supportsAllDrives": "true",
                "pageSize": 50,
                "fields": "files(id,name,mimeType)",
            },
        )
        if r.status_code != 200:
            print(f"[4/4] files.list → HTTP {r.status_code}: {r.text[:300]}")
            return 4
        files = r.json().get("files", [])
        print(f"[4/4] {len(files)} ítem(s) en la unidad:")
        for f in files:
            print(f"      - {f['name']}  ({f['mimeType']})")

    print("\nOK — cadena completa funcionando, sin ninguna clave almacenada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
