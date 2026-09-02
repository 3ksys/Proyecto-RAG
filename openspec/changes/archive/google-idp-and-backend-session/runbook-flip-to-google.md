# Runbook — voltear el IdP a Google en dev

Lo que este documento sirve: el orden. Casi todo lo demás ya está en el código.

**El orden NO es negociable y el motivo es concreto:** un frontend nuevo contra un backend
viejo manda un token que el middleware no sabe validar, y un backend con el firmante
configurado contra un frontend viejo recibe un id_token de Google que ya rechaza. En los
dos casos el síntoma es «el login está roto» con las dos mitades pareciendo correctas.

---

## 0. Antes de empezar — tres cosas que no dependen de este repo

**(a) Los dos secrets de AWS Secrets Manager, en TRES pasos y en este orden.** La primera
versión de este runbook decía solo «crearlos a mano» y omitía los otros dos. Crear los
secrets NO alcanza: `infra/terraform/main.tf` mantiene una **allowlist de ARNs exactos**, y
su propio comentario advierte que un secreto ausente de esa lista deja el ExternalSecret en
`SecretSyncedError` por acceso denegado — con el síntoma apuntando al ExternalSecret y no al
IAM.

**a.1 — Crear los secrets.** Desde CloudShell, que es donde esta fase corre según
`infra/secrets/README.md`. El par RS256 conviene generarlo AHÍ, no local: así la clave
privada nunca sale de AWS.

```bash
export REGION=us-east-1 PROJECT=mobeats-kb ENV=dev

# Prompt oculto: el secret no entra al historial del shell.
read -rs -p "Google client secret: " GOOGLE_SECRET; echo
aws secretsmanager create-secret --region "$REGION" \
  --name "$PROJECT/$ENV/google-oauth" \
  --description "OAuth client secret del client de Google de Tekiio (dev)" \
  --secret-string "$(jq -n --arg s "$GOOGLE_SECRET" '{"client-secret":$s}')"
unset GOOGLE_SECRET

umask 077
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out private.pem
openssl rsa -pubout -in private.pem -out public.pem
aws secretsmanager create-secret --region "$REGION" \
  --name "$PROJECT/$ENV/session-token" \
  --description "Par RS256 con el que el api firma su token de sesion (dev)" \
  --secret-string "$(jq -n --arg priv "$(cat private.pem)" --arg pub "$(cat public.pem)" \
      '{"private-key-pem":$priv,"public-key-pem":$pub}')"
shred -u private.pem 2>/dev/null || rm -f private.pem
rm -f public.pem
```

`jq -n --arg` es lo que escapa los saltos de línea del PEM correctamente; armar ese JSON a
mano se rompe. Y **borrar el `private.pem`**: el home de CloudShell persiste.

Si alguno ya existe, `create-secret` falla con `ResourceExistsException` y **eso es
correcto**. No sobreescribir con `put-secret-value` sin saber qué había.

**Verificar QUÉ se guardó, no solo que se guardó.** Este control FALTABA y el error ocurrió:
en dev quedó el **Client ID** guardado como `client-secret`. Los dos valores se copian de la
misma pantalla de la consola de GCP, así que confundirlos es el error natural, y **nada
posterior lo detecta**: `Settings` no puede saber si un string es el secret correcto, y Google
recién responde `invalid_client` en el primer intercambio de código — con el motivo solo en el
log del api, por diseño (D11). El síntoma que ve la persona es `callback_failed`, que no
distingue esto de otras cinco causas.

El TAMAÑO lo delata sin imprimir nada: un client secret de Google es `GOCSPX-` + 28 =
**35 bytes**, y el Client ID de este proyecto son **72**.

Se mide con `${#CS}` sobre una sustitución de comando, NO con `wc -c` sobre un archivo escrito
por `jq -r`: `jq -r` agrega un salto de línea, así que `wc -c` devuelve **36** para un secret
correcto de 35 y el control marcaría MAL un valor bueno. La sustitución de comando come el salto.

**Dos valores equivocados, los DOS medidos en dev — ninguno era el secret:**

| lo guardado | largo | cómo se detectó |
|---|---|---|
| el **Client ID** pelado | 72 | coincide al byte con el Client ID, que es público |
| un **párrafo de prosa** citando `GOCSPX-...` y el Client ID | 521 | `GOCSPX-` presente pero seguido de `...`: el secret venía ELIDIDO en el origen |

El segundo es el caso importante y el que casi se nos pasa: el valor **contiene** el prefijo
`GOCSPX-`, así que cualquier chequeo de subcadena lo aprueba, pero después del prefijo hay
puntos suspensivos en vez de los 28 caracteres. El secret nunca viajó. Se localizó mapeando
cada alfanumérico a `A` y todo lo demás a `.` —que no revela ningún contenido— y viendo tres
separadores donde tenían que ir 28 caracteres.

**De ahí la lección: el chequeo tiene que ser de FORMA EXACTA, anclado a los dos extremos.**
Los chequeos incrementales que usé (largo, después prefijo, después subcadena) necesitaron
tres vueltas; un solo `grep -qxE` los habría cerrado los dos de una:

```bash
CS=$(aws secretsmanager get-secret-value --region "$REGION" \
  --secret-id "$PROJECT/$ENV/google-oauth" --query SecretString --output text \
  | jq -r '."client-secret"')
printf %s "$CS" | grep -qxE 'GOCSPX-[A-Za-z0-9_-]{28}' \
  && echo "forma OK" || echo "forma MAL: no es GOCSPX- + 28 caracteres de [A-Za-z0-9_-]"
printf 'largo=%s (esperado 35)\n' "${#CS}"
unset CS
```

Si está mal, ahí SÍ corresponde `put-secret-value` —ya se sabe qué había— con el mismo
`jq -n --arg` de arriba, y después **forzar el resync** del ExternalSecret, porque su
`refreshInterval` es de 1 h y hasta entonces el pod seguiría con el valor viejo:

```bash
kubectl -n mobeats-kb-dev annotate externalsecret mobeats-kb-app \
  force-sync="$(date +%s)" --overwrite \
  && echo "resync forzado" \
  || echo "FALLO el resync -> revisar el tunel SSM (infra/secrets/README.md §1)"
```

**`kubectl` exige el túnel SSM ARRIBA, y su caída NO se distingue de un éxito si no se
mira el código de salida.** El endpoint del EKS es privado (`endpoint_public_access = false`),
así que el kubeconfig apunta a `https://localhost:6443` y sólo funciona mientras el
port-forward de `infra/secrets/README.md` §1 corra en otra terminal. Cuando ese túnel se cae,
`kubectl` falla con `connection to the server localhost:6443 was refused` — y **un `echo` de
éxito puesto después, sin encadenar por `&&`, se imprime igual**. Pasó: el `put-secret-value`
funcionó, el `annotate` falló, y el mensaje dijo «resync forzado». De ahí el `&&`/`||` del
bloque de arriba, que es lo único que hace observable la diferencia.

Sin el resync forzado el valor nuevo llega igual, pero recién al vencer el `refreshInterval`
de 1 h. No es una falla silenciosa permanente; es una espera silenciosa de hasta una hora.

**a.2 — Habilitarlos en IAM.** Ya está en el repo: `infra/terraform/main.tf` tiene los dos
`data "aws_secretsmanager_secret"` y sus dos entradas en `secret_arns`. Correr `apply:dev`.

Terraform NUNCA ve los VALORES de estos secretos, solo sus ARNs, y los deriva por NOMBRE
armado con `${var.project}/${var.environment}/...`. Por eso no hace falta —ni conviene—
pasarle el contenido a nadie para este paso.

**a.3 — Recién ahí** el ExternalSecret puede sincronizar (paso 1 de este runbook).

Sin `client-secret` **ningún login funciona**, y eso está medido, no supuesto: Google
responde `400 invalid_request / client_secret is missing` al intercambio de código.

**(b) El paso 4 del pedido a infraestructura: que el admin de Workspace haya marcado el
Client ID como confiable.** Confirmarlo ANTES de desplegar. Si sigue bloqueado, el login
falla y desde nuestro lado se ve como un error sin causa aparente — el propio pedido lo
advierte. `POST /auth/session` devuelve un 401 genérico en ese caso, así que el log del
api es el único lugar donde se ve el motivo.

**(c) Corregir el pedido antes de pedir el client de PRODUCCIÓN.** El documento que circuló
afirma:

> **Ningún client secret.** La aplicación usa PKCE con cliente público, así que no hay
> secreto que generar, guardar ni rotar.

**Es falso**, y la contradicción está en el mismo documento: el paso 3 pide tipo
**"Web application"**, que es el tipo CONFIDENCIAL de Google, y Google le genera un secret
incondicionalmente. Google no tiene un tipo de cliente público para web. El PDF no tiene
fuente en este repo, así que esta corrección es manual.

---

## 1. Backend primero

**El ExternalSecret NO se aplica crudo — corrección posterior al 4R (2026-08-27).** La
primera versión de este paso decía `kubectl apply -f infra/secrets/40-external-secret-app.yaml`
y eso ROMPE la app entera, no solo el auth: el archivo tiene dos placeholders
(`REPLACE_RDS_HOST`, `REPLACE_ELASTICACHE_HOST`) que su `template:` interpola en
`APP_DATABASE_URL`, `REDIS_URL` e `IDENTITY_DATABASE_URL`. Un `apply` directo los escribe
LITERALES sobre un Secret que hoy funciona, y las tres conexiones se caen. El procedimiento
canónico —con el `sed`— está en `infra/secrets/README.md` §1, que ya advierte esto.

**Precondición: el repo tiene que estar EN CloudShell.** El `sed` lee un archivo del repo y
CloudShell arranca sin él: falla con `No such file or directory` y `kubectl apply` recibe cero
objetos. `git clone <repo> && cd ai-knowledgebase && git checkout dev` (o `git pull`) primero —
mismo requisito que `README.md` §2 ya declara para el chart.

**Y el `wait` de abajo NO detecta esa falla.** Si el `sed` no aplicó nada, el ExternalSecret que
ya vive en el cluster desde la Fase E sigue ahí y `wait --for=condition=Ready` devuelve
`condition met` sincronizando las claves VIEJAS. Ese verde no dice nada sobre las nuevas: lo
único que las prueba es el `describe` del final.

**El `describe` es el instrumento correcto, no `get -o jsonpath`.** `describe` imprime nombre y
TAMAÑO de cada clave, nunca su valor, así que además delata una clave presente pero VACÍA —
que un listado de nombres a secas oculta. (La versión anterior de este paso usaba
`-o jsonpath` con sintaxis de go-template; kubectl la rechaza con
`unrecognized character in action: U+002C`.)

```bash
RDS_HOST=$(aws rds describe-db-instances --region us-east-1 \
  --db-instance-identifier mobeats-kb-dev-postgres \
  --query 'DBInstances[0].Endpoint.Address' --output text)
ELASTICACHE_HOST=$(aws elasticache describe-replication-groups --region us-east-1 \
  --replication-group-id mobeats-kb-dev-valkey \
  --query 'ReplicationGroups[0].NodeGroups[0].PrimaryEndpoint.Address' --output text)
echo "rds=$RDS_HOST  valkey=$ELASTICACHE_HOST"   # NO seguir si alguno esta vacio

sed -e "s#REPLACE_RDS_HOST#${RDS_HOST}#" -e "s#REPLACE_ELASTICACHE_HOST#${ELASTICACHE_HOST}#" \
  infra/secrets/40-external-secret-app.yaml | kubectl apply -f -

kubectl -n mobeats-kb-dev wait --for=condition=Ready externalsecret/mobeats-kb-app --timeout=120s

# Las TRES claves nuevas, SIN imprimir sus valores:
kubectl -n mobeats-kb-dev describe secret mobeats-kb-app-secret \
  | grep -E "OIDC_CLIENT_SECRET|SESSION_TOKEN_(PRIVATE|PUBLIC)_KEY_PEM"
```

**Son TRES claves en el Secret, no cuatro** (la versión anterior de este paso decía cuatro):
el par RS256 son dos, más el client secret. Y se verifican por el nombre del `template:`, no
por el `secretKey`: `googleClientSecret` / `sessionPrivateKey` / `sessionPublicKey` son alias
de fetch que NO aparecen en el Secret. Grepear por esos alias daría cero con la sincronización
perfecta — un falso negativo que se lee como «no sincronizó».

Después desplegar el api con la imagen que ya incluye B1+B2.

**Cómo saber que arrancó bien, y qué significa si no.** `Settings` es fail-closed en dos
cross-checks, así que un pod que no arranca está diciendo algo preciso:

| El pod no arranca diciendo | Significa |
|---|---|
| `GOOGLE_WORKSPACE_HD must be set...` | issuer de Google con `hd` vacío. Es la combinación que aceptaría CUALQUIER cuenta de Google |
| `Session token configuration is incomplete: ...` | el firmante quedó a medias — clave sin par, o sin issuer/audience |
| `OIDC_CLIENT_SECRET must be set once...` | el firmante está configurado pero el secret no llegó: ningún login podría arrancar |
| `SESSION_TOKEN_TTL_SECONDS ... exceeds` | confusión segundos/milisegundos |

Que el pod se niegue a arrancar es el comportamiento CORRECTO en los cuatro casos. La
alternativa era un proceso corriendo que falla en el primer login, donde el operador ve un
login roto y ningún error de configuración.

## 2. Frontend después

`.gitlab/ci/build.yml` ya tiene el issuer y el Client ID de Google. Re-correr `build:api` y
`build:frontend` y desplegar.

Los `NEXT_PUBLIC_*` se **inlinean en build time**, así que cambiar el valor exige rebuild —
no alcanza con reiniciar el pod.


**Cómo se despliega en la práctica, y por qué el orden de arriba NO se puede ejecutar por
partes con el pipeline actual.** `deploy:dev` (`.gitlab/ci/deploy.yml`) hace **un solo**
`helm upgrade` que mueve api y frontend juntos con el mismo `image.tag`: no existe un job que
despliegue solo el backend. Buscar cómo hacerlo por mitades es tiempo perdido.

Eso no rompe el invariante, lo satisface por otra vía: las dos mitades salen del MISMO commit,
así que nunca hay un frontend nuevo contra un backend viejo de forma estable. Sí hay una
ventana de segundos durante el rollout —dos Deployments distintos— en la que un pod nuevo
puede hablarle a uno viejo; en dev eso son logins fallidos transitorios, no un estado a
corregir.

El orden de esta sección sigue siendo la referencia para un despliegue MANUAL (helm desde
CloudShell) y para razonar el rollback, que sí es por mitades.

Precondición del job, no de este runbook: `deploy:dev` es `when: manual` y sólo aparece en
pipelines de push a `dev`, con `needs: [build:api, build:frontend]`. Si esos dos no corrieron
en el pipeline, no hay nada que desplegar.

## 3. Verificar el login real

Con una cuenta `@tekiio.com.ar`. Qué mirar, en orden:

> **2026-09-02 (`multi-domain-workspace-access`):** esta sección sigue siendo el chequeo correcto
> del flip a Google, pero **no verifica** el cambio a múltiples dominios de Workspace:
> `@tekiio.com.ar` es el dominio que ya funcionaba, así que un login exitoso con esa cuenta pasa
> igual si el segundo dominio quedó admitido o si sigue rechazado. Para verificar ESE cambio hay
> que usar una cuenta del dominio nuevo — ver
> `openspec/changes/multi-domain-workspace-access/deploy-verification.md`.

1. El botón dice «Iniciar sesión con Google» y redirige a `accounts.google.com`.
2. Vuelve a `/auth/callback` y de ahí a `/`.
3. En DevTools → Network hay un `POST /auth/session` con **200**, y su respuesta trae
   `session_token`, **no** un id_token de Google.
4. Los requests siguientes llevan `Authorization: Bearer <ese token>`.

**Si el login falla, el código del error dice dónde mirar** (design D11):

| `/login?error=` | Dónde está el problema |
|---|---|
| `callback_failed` | El intercambio o el id_token. **El motivo está solo en el log del api**, a propósito: es información de nuestra configuración |
| `inactive_account` | La persona existe y está `inactive` en `users` |
| `access_check_failed` | No hay fila en `users` para ese email — probablemente falta darla de alta |
| `invalid_token` | `idp_subject` que no coincide, o `iat` anterior a `tokens_valid_from` |
| `no_project_access` | Entró bien; no tiene ninguna colección asignada |

## 4. Rollback

**Por configuración, sin tocar código**, porque Cognito sigue existiendo: descomentar el
bloque de Cognito en `values-dev.yaml`, revertir los dos valores de `build.yml`, y **vaciar
los cuatro `SESSION_TOKEN_*`**. Con el firmante sin configurar el backend vuelve a validar
el id_token del IdP, que es el comportamiento anterior.

Ese vaciado es la parte que se olvida: dejar el firmante configurado con issuer de Cognito
haría que el middleware siga esperando nuestro token mientras el frontend manda uno de
Cognito.

Los dos valores de Cognito quedaron comentados en `values-dev.yaml` **precisamente para
esto**. No borrarlos.

El rollback del CÓDIGO, si hiciera falta, es del commit de frontend+backend en conjunto,
nunca de una mitad.

---

## Lo que este cambio ROMPE, declarado

**Toda persona ya activada contra Cognito queda AFUERA hasta que se resetee su fila.**
`users.idp_subject` guarda el `sub` del IdP con el que la fila se activó, y Google emite un
`sub` completamente distinto. La guarda de `identity_adapter.py:113`
—`status == "active" and idp_subject != sub`— rechaza ese login.

**El paso de datos SÍ estaba anticipado, y la versión anterior de esta nota lo negaba mal.**
Está en los comentarios de `infra/secrets/60-bootstrap-admin.yaml` (:48-57), con el `UPDATE`
incluido y declarándose «no está en ningún otro lado». Lo cierto es lo más acotado: no figura
en ningún artefacto de ESTE cambio, y no había nada EJECUTABLE — sólo un comentario que había
que encontrar. Ahora hay un Job, `infra/secrets/61-reset-idp-subject.yaml`, que descubre el
`org_id`, aplica la sentencia única, verifica dentro de la transacción y hace rollback si el
UPDATE no aplicó.

El síntoma es `/login?error=invalid_token`, que la tabla del paso 3 atribuye correctamente a
«`idp_subject` que no coincide» — pero sin la causa de migración, que es la única razón por la
que puede pasarle a TODO el mundo a la vez y no a una persona aislada.

El reset tiene que ser **UNA SOLA sentencia**, y eso no es estilo:

```sql
UPDATE users SET status = 'pending', idp_subject = NULL WHERE email = :email;
```

`users_active_requires_idp_subject` es `CHECK (status <> 'active' OR idp_subject IS NOT NULL)`,
así que un `UPDATE users SET idp_subject = NULL` a secas sobre una fila `active` **viola la
constraint**. Hay que bajar el `status` en el mismo statement. Después el primer login con
Google reactiva la fila y graba el `sub` de Google (`_ACTIVATE_PENDING_SQL`).

NO aplica a una fila recién creada por `60-bootstrap-admin.yaml`: nace en `pending` con
`idp_subject` NULL, y el primer login la activa sin más. El diagnóstico más barato es
intentar el login: si cae en `invalid_token`, es esto.
**`NEXT_PUBLIC_DEV_AUTOLOGIN` es incompatible con el modo sesión.** Obtiene un token de
Keycloak por password grant, salteando el endpoint de intercambio, así que el middleware lo
rechazaría. Dejarlo apagado cuando el backend está en modo sesión.

**Corrección del 4R (RESIL-004): la versión anterior de este párrafo afirmaba que la falla
es "ruidosa —401 inmediato— no silenciosa". Era FALSO.** El gate `_isDevAutoLogin()` exige
un issuer con forma de realm de Keycloak, así que contra Google retorna `false` **antes de
cualquier request**: no había 401, ni línea de log del api, ni error en el cliente. Una
variable mal dejada en `true` no producía ninguna señal observable. Ahora el skip emite un
`console.warn` explicando por qué se salteó — una línea, y la diferencia entre una
misconfiguración que se ve y una que no.

**Un 401 ya no intenta recuperarse.** Antes disparaba una renovación silenciosa. Ese
mecanismo no puede existir contra Google: usaba un iframe oculto y Google responde su
authorize endpoint con `X-Frame-Options: DENY`. Ahora un 401 termina la sesión y manda al
login.

**La sesión dura 8 h y después termina.** No hay renovación. Un request en vuelo en ese
momento recibe un 401 y la persona se vuelve a loguear.

## Deuda que este cambio NO resuelve

- **Rotación de la clave de firma.** RS256 admite solapamiento (publicar dos públicas,
  firmar con la nueva), pero no está implementado. Rotar hoy invalida todas las sesiones
  vivas.
- **El botón dice «con Google» con un icono de flecha genérico.** Los lineamientos de
  branding de Google prescriben estilos para el botón de sign-in. Revisar antes de prod.
- **Sesión persistente entre días** (BFF con cookies), si el re-login a las 8 h molesta en
  la práctica.
- `openspec/config.yaml` sigue describiendo «Cognito on AWS, JWT + Redis blacklist
  revocation», y PRD :75/:117 divergen. Editar DESPUÉS de `review-start`: la mitad
  trackeada del target de review se llena con cualquier archivo modificado.
