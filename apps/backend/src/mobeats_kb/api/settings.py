"""Application settings — typed configuration from the environment (B2.4).

These values are NOT hardcoded in the composition root (``api/dependencies.py``):
the OIDC ``issuer``/``jwks_uri``/``audience`` and the Valkey ``redis_url`` come
from the environment (ConfigMap ``mobeats-kb-*-config`` + Secret in K8s, ``.env``
in local dev). The canonical ``audience`` is ``mobeats-backend`` end-to-end
(realm clientId == ``auth.audience`` in values == this default) — see tasks.md
header. Swapping Keycloak (local) → Cognito (AWS, B8) is a values change only:
``issuer``/``jwks_uri`` point at the IdP, zero code (design §0/§7, R6).

B3.1 cleanup: ``get_settings()`` lives HERE (not in ``api/dependencies.py`` or
``infrastructure/persistence/postgres/session.py``). Both callers import from this
module, so there is ONE canonical singleton and no circular-import risk
(``settings.py`` has no local imports from other mobeats_kb modules).
"""

from __future__ import annotations

import uuid
from functools import lru_cache
from typing import Any

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from mobeats_kb.ports.query_tuning_port import QueryTuning

# The TWO spellings Google's own "Verify the ID token" guidance says an `iss`
# may carry. Order is irrelevant (jose does a membership test), but keep both:
# dropping either one re-opens RISK-003. See `Settings.oidc_issuers`.
_GOOGLE_ISSUERS: tuple[str, ...] = ("accounts.google.com", "https://accounts.google.com")


# Upper bound for SESSION_TOKEN_TTL_SECONDS. Bounded rather than merely positive:
# the realistic failure is not somebody deliberately choosing a 300-day session, it
# is seconds/milliseconds confusion — `28800000` sitting next to `28800` in a values
# file would issue tokens valid for 333 days and nothing downstream would object.
#
# MODULE level, not a class attribute: pydantic turns a leading-underscore class
# attribute into a `ModelPrivateAttr`, so `_SESSION_TOKEN_TTL_MAX_SECONDS` was
# not an int and the comparison raised `TypeError: '>' not supported between
# instances of 'int' and 'ModelPrivateAttr'` for every Settings() construction in
# the suite.
_SESSION_TOKEN_TTL_MAX_SECONDS = 24 * 60 * 60

# Default for `oidc_token_endpoint`: the local Keycloak realm, same shape as the
# `oidc_issuer`/`oidc_jwks_uri` defaults.
#
# MODULE level rather than inline in the field, and not for style: ruff's S105
# heuristic fires on a name containing "token" and reports the diagnostic on the STRING
# line, while `ruff format` insists on wrapping a line that long into parentheses — so
# an inline suppression on the assignment line and the formatter fight each other in a
# loop. Extracting it keeps the string and its suppression on one line permanently.
#
# (And do not spell the suppression directive out in prose here: ruff parses it as a
# real directive wherever it appears and warns that the bare form is invalid.)
_DEFAULT_OIDC_TOKEN_ENDPOINT = (
    "http://mobeats-kb-keycloak:8080/realms/mobeats/protocol/openid-connect/token"  # noqa: S105, E501 - an endpoint URL, not a secret
)


class Settings(BaseSettings):
    """Runtime configuration, populated from environment variables.

    Env var names are derived from the field names (``oidc_issuer`` →
    ``OIDC_ISSUER``). Defaults target the LOCAL Keycloak realm so dev works
    out-of-the-box; production overrides them via the K8s ConfigMap/Secret.
    """

    model_config = SettingsConfigDict(env_prefix="", case_sensitive=False, extra="ignore")

    # --- OIDC / JWT validation (consumed by OIDCAuthAdapter) ----------------- #
    # ONE string, on purpose — a ConfigMap value is a string. The set of
    # ACCEPTED issuers is derived from it by ``oidc_issuers`` below, which is
    # what actually reaches the adapter.
    oidc_issuer: str = "http://mobeats-kb-keycloak:8080/realms/mobeats"
    oidc_jwks_uri: str = (
        "http://mobeats-kb-keycloak:8080/realms/mobeats/protocol/openid-connect/certs"
    )
    # CANONICAL audience — must equal the confidential client's clientId in the
    # realm and ``auth.audience`` in the Helm values (tasks.md header).
    oidc_audience: str = "mobeats-backend"
    # JWKS in-memory cache TTL (seconds). Default 1h (design §2.2 point 5).
    oidc_jwks_cache_ttl: int = 3600

    # --- Google Workspace domain check (identity-authz-and-areas §5) -------- #
    # OPERATOR surface (env `GOOGLE_WORKSPACE_HD`), and since
    # multi-domain-workspace-access a COMMA-SEPARATED list. Code MUST NOT read
    # this raw string: the value every consumer reads is the FILTERED tuple
    # `google_workspace_hds` right below (comma-split, stripped, blanks
    # dropped). OIDCAuthAdapter._require_workspace_domain requires an ID
    # token's `hd` to equal EXACTLY one member of that tuple — but ONLY when
    # the tuple is non-empty. "Non-empty" always means the FILTERED tuple,
    # never this string: `" , , "` is truthy here and empty there, and
    # treating it as configured is exactly the fail-open
    # `_require_google_workspace_hd_when_google_is_the_issuer` below exists to
    # prevent. `if not settings.google_workspace_hd:` type-checks clean and is
    # the wrong check — nothing but this comment stands between the next
    # consumer and that mistake.
    # UNRESOLVED at design time ("Dominio de Workspace para el check de `hd`:
    # valor exacto a configurar", design.md §11); empty by default on purpose
    # (orchestrator correction, 2026-08-24): Keycloak (local) and Cognito
    # (still live during the S1->S2 transition) never emit `hd` at all, so an
    # empty value here means "no Workspace domain to check" — the truthful
    # state for both — and OIDCAuthAdapter skips the `hd` check entirely
    # rather than rejecting every login from them. This is NOT a silent gap:
    # `_require_google_workspace_hd_when_google_is_the_issuer` below refuses
    # to start the process at all if `oidc_issuer` names Google and this is
    # still empty, so the one deployment where an empty value would actually
    # be dangerous (a real Google issuer with no domain configured) cannot
    # boot in the first place. Filled in when the Google Cloud project lands
    # (tasks.md 4.5).
    google_workspace_hd: str = ""

    @property
    def google_workspace_hds(self) -> tuple[str, ...]:
        """The set of Workspace domains an ID token's ``hd`` claim may match.

        (multi-domain-workspace-access): ``google_workspace_hd`` accepts a
        comma-separated list so ONE organization spanning multiple Google
        Workspace domains (e.g. a ``.com`` and a ``.com.ar`` variant) can log
        in without a schema change — there is exactly one org here, just more
        than one domain name for it.

        NOT the same shape as ``oidc_issuers`` below despite looking similar
        (a ``str`` field plus a derived tuple property): that property is a
        CLOSED, hardcoded expansion of exactly two known Google `iss`
        spellings and parses no operator input at all. This one parses OPEN,
        operator-supplied configuration, so it has real blank-filtering to
        get right — bare ``"".split(",")`` returns ``['']``, a one-element
        list holding a blank string, which is truthy. Any caller that tests
        the RAW split for truthiness (instead of the filtered result) would
        treat a comma/whitespace-only value as "configured", silently
        recreating the fail-open state
        ``_require_google_workspace_hd_when_google_is_the_issuer`` below
        exists to prevent. Hence: split on commas, strip each part, drop
        blanks — every emptiness check downstream MUST test THIS filtered
        tuple, never the raw string. There are two such checks today, and they
        are named rather than numbered on purpose: the first version of this
        docstring pointed at a LINE NUMBER, and the same commit that wrote it
        inserted ~26 lines above the target — so the reference was already
        wrong the moment it was committed, and it has moved twice since. A
        line number is stale as soon as anything is inserted; a name is not.
        The
        two are ``_require_google_workspace_hd_when_google_is_the_issuer`` and
        ``_require_coherent_self_service_provisioning``, both
        ``@model_validator(mode="after")`` methods below. Neither of them is
        "this validator": this is a ``@property`` and validates nothing.
        """
        return tuple(part.strip() for part in self.google_workspace_hd.split(",") if part.strip())

    # --- Self-service auto-provisioning (self-service-tekiio-provisioning D1) #
    # Feature gate. Empty means "off" and reproduces today's `CODE_UNKNOWN_USER`
    # rejection exactly (`PostgresIdentityAdapter.resolve` — there is no row and
    # provisioning does not exist until an operator opts in). Non-empty is
    # refused at boot unless ALL FOUR of
    # `_require_coherent_self_service_provisioning`'s preconditions hold — see
    # that validator for why each one guards a DIFFERENT failure mode.
    self_service_org_id: str = ""

    # --- Session token the APP signs itself (google-idp-and-backend-session) - #
    # Consumed by RS256SessionTokenAdapter. Measured cause: Google refuses the
    # authorization-code exchange without `client_secret`, so the exchange moved
    # server-side; once the backend is in that path it signs its own session token
    # instead of handing Google's ID token back to the browser (design D1).
    #
    # EMPTY IS THE PRE-FLIP STATE, and it is legal. These four being configured IS the
    # switch that turns the new login flow on (`session_auth_enabled` below): with them
    # empty the backend keeps validating the IdP's ID token, which is what lets it ship
    # and run before the five config values move to Google.
    #
    # `_require_coherent_session_token_config` below rejects the PARTIAL states, which
    # boot fine and then fail on the first login — the worst place to find a missing env
    # var.
    #
    # (This comment said "B1 ships the adapter UNWIRED... wiring is atomic with B2" until
    # the 4R caught it. B2 landed in the same change and wired it.)
    # SecretStr, not str — RISK-001, CRITICAL from the 4R. This was a bare `str` while
    # `oidc_client_secret` below was already a SecretStr, and the comment on THAT field
    # states the rule this one broke: pydantic reprs Settings in validation errors, so a
    # secret that relies on nobody printing it leaks on the first traceback. The private
    # key is the MORE powerful of the two — whoever holds it can mint a valid session
    # token for ANY `sub`, which does not bypass the token-confusion mitigation so much as
    # forge the token that mitigation trusts.
    session_token_private_key_pem: SecretStr = SecretStr("")
    # The PUBLIC key stays a plain `str` on purpose: it is meant to be publishable, and
    # wrapping it would make it harder to use for no benefit. Pinned by
    # `test_the_public_key_is_NOT_a_secret`.
    session_token_public_key_pem: str = ""
    session_token_issuer: str = ""
    session_token_audience: str = ""
    # Label for the CURRENT signing key, joining the "all or none" core group
    # (design D4 #2, self-service-tekiio-provisioning): a `kid`-keyed verifier
    # cannot resolve a key it has no label for, so a signer configured without a
    # kid is exactly as broken as one configured without an issuer. Not a secret —
    # a kid names a key pair, it is not cryptographic material — so it lives in the
    # ConfigMap, not the Secret (see charts/mobeats-kb/templates/configmaps.yaml).
    session_token_kid: str = ""
    # --- Rotation overlap (design D4 #5-#9, D7): OPTIONAL, but coherent as a pair.
    # Empty is the no-overlap state and is legal — most of this token's life. When
    # BOTH are set, `verify_token` also trusts tokens signed with this previous key
    # while `issue()` keeps signing only with the current one. The previous PUBLIC
    # key is still Secret material (it is key material, just not the active one);
    # its `kid` label is ConfigMap, same reasoning as `session_token_kid` above.
    session_token_public_key_pem_previous: str = ""
    # NORMALISED (stripped) by `_strip_previous_kid` below — RISK-004. The boot
    # validator evaluated this pair STRIPPED and returned early when both were
    # empty, while `get_session_token_issuer` tested this field UNSTRIPPED, so a
    # whitespace-only kid with an empty PEM passed the "both or neither" refusal
    # AND put a `"   "` key with empty material into the trusted `{kid: pem}` map.
    session_token_kid_previous: str = ""
    session_token_ttl_seconds: int = 8 * 60 * 60
    # Clock-skew tolerance passed EXPLICITLY to python-jose rather than left to its
    # default. The adapter's test asserts this value changes an outcome, because a
    # configured-but-ignored option is a silent no-op and this repo already shipped
    # one (an oidc-client-ts `pkce_method` that did nothing).
    session_token_leeway_seconds: int = 30

    # --- Credenciales del intercambio de código (design D10) ----------------- #
    # Consumed by HttpCodeExchangeAdapter. The endpoint is CONFIGURATION, never a
    # hardcoded Google URL: hardcoding it would leave local Keycloak development
    # without a path through this flow and force a second token validator to survive
    # in local environments, which is exactly what design D6 forbids — in the
    # environment that gets audited least. Default is the local Keycloak realm, same
    # shape as `oidc_issuer`/`oidc_jwks_uri` above.
    oidc_token_endpoint: str = _DEFAULT_OIDC_TOKEN_ENDPOINT
    # NO separate client-id field ON PURPOSE. `oidc_audience` already IS the client id
    # — the ID token's `aud` equals it, and this file's own comment on that field says
    # it must match `NEXT_PUBLIC_OIDC_CLIENT_ID`. A second field holding the same value
    # is a drift waiting to happen, and the failure it produces (an exchange that works
    # while token validation 401s, or the reverse) presents as "the login is broken"
    # with both halves looking correct.
    #
    # SecretStr, not str: pydantic repr's Settings in validation errors and anything
    # that logs configuration at startup would print it. A secret that relies on
    # nobody printing it is a secret that leaks on the first traceback.
    oidc_client_secret: SecretStr = SecretStr("")

    @property
    def oidc_issuers(self) -> tuple[str, ...]:
        """The issuer value(s) a token's ``iss`` may match (RISK-003).

        ``oidc_adapter.py``'s module docstring has claimed since S2 that BOTH
        Google spellings are accepted, and its ``__init__`` types ``issuer`` as
        ``str | tuple[str, ...]`` to allow it — but the composition root passed
        ``settings.oidc_issuer`` (a plain ``str``) straight through, so exactly
        ONE spelling was ever accepted. In a change whose entire point is moving
        to Google, that is a live 401 risk, not a documentation slip.

        WHY THE TUPLE AND NOT A DOCSTRING FIX. Google's own "Verify the ID
        token" guidance states the ``iss`` value must be ``accounts.google.com``
        OR ``https://accounts.google.com`` — its discovery document advertises
        the ``https://`` form, and the bare form is still emitted. Accepting one
        of the two means a token that Google considers valid, and that this
        service's own documentation says it accepts, gets a 401 for a reason no
        log line explains. So the tuple gets wired; the docstring was right.

        DELIBERATELY NOT A GENERAL RULE. This expands EXACTLY the two known
        Google spellings and nothing else. There is no "strip the scheme" or
        "also accept http://" generalisation: for Keycloak or Cognito the
        configured value is returned alone, because for those issuers a second
        accepted ``iss`` would be a widened trust boundary bought for nothing.
        """
        issuer = self.oidc_issuer.strip()
        if issuer in _GOOGLE_ISSUERS:
            return _GOOGLE_ISSUERS
        return (issuer,)

    # --- Valkey / Redis (consumed by the arq worker pool) -------------------- #
    # B1 pattern: REDIS_URL from the ConfigMap ``mobeats-kb-valkey-config`` +
    # the password from the Secret ``mobeats-kb-valkey-secret``. The JWT
    # revocation blacklist that used to ALSO live here (ValkeyBlacklistAdapter,
    # ADR-002) was retired by identity-authz-and-areas §5: Google ID tokens
    # never carry a `jti`, so a `jti`-keyed blacklist has no key to key on.
    # Revocation is now `users.status`/`users.tokens_valid_from` (Postgres).
    # This setting STAYS — the arq worker pool is still Redis-backed.
    redis_url: str = "redis://mobeats-kb-valkey:6379/0"

    # --- Postgres / RLS (Alembic env.py + persistence layer) ----------------- #
    # B1 pattern: the CloudNativePG Service ``mobeats-kb-postgres-rw`` and base
    # ``mobeats_kb``. The async driver (``postgresql+asyncpg``) is used both by
    # the Alembic ``env.py`` (migrations, owner role) and at runtime. Tests
    # override this via the ``DATABASE_URL`` env var to point at a testcontainer.
    # NOTE: migrations run as the OWNER role (``mobeats_kb``); the app runtime
    # connects as ``mobeats_app`` (no BYPASSRLS) — different roles, same DB.
    database_url: str = "postgresql+asyncpg://mobeats_kb@mobeats-kb-postgres-rw:5432/mobeats_kb"

    # --- Runtime app database URL (B3.0) ------------------------------------- #
    # DISTINCT from ``database_url`` (owner/Alembic). This URL connects as
    # ``mobeats_app`` (no BYPASSRLS) — the role the API uses at runtime.
    # Tests override this via the ``APP_DATABASE_URL`` env var to point at a
    # testcontainer. Production sets it from the Secret mobeats-kb-postgres-secret.
    app_database_url: str = (
        "postgresql+asyncpg://mobeats_app:mobeats_app_local@mobeats-kb-postgres-rw:5432/mobeats_kb"
    )

    # --- Reconciliador de fuentes huerfanas ---------------------------------- #
    # Conecta como `mobeats_reconciler`, el unico rol que puede barrer entre
    # tenants (migracion e6f7a8b9c0d1). VACIO POR DEFECTO A PROPOSITO: ese rol se
    # crea NOLOGIN, asi que un entorno sin cablear es el estado esperado y el
    # barrido simplemente no corre. Produccion lo setea desde el secrets manager.
    reconciler_database_url: str = ""

    # --- Sync de Google Drive (drive-shared-drive-sync, D25) ----------------- #
    # TRES settings SEPARADAS, una por proposito. Conflacionarlas ya produjo un
    # medio flag: la version previa del diseno usaba la ausencia del DSN del
    # sync como palanca de rollback, y el `PUT` del link encola por Redis
    # (`ArqQueueAdapter`), no por Postgres -- con el DSN vacio el cron quedaba
    # inerte y el alta SEGUIA encolando.
    #
    # Las dos que el `PUT` necesita llegaron con el clúster C; los techos del
    # motor con el D (desviacion D-D1); `DRIVE_SYNC_DATABASE_URL` -- la
    # capacidad del cron -- con el F (2.44), que es lo unico que 2.44 agrega.

    # POLITICA: gatea el cron Y el encolado del PUT. Nace APAGADO -- apagarlo
    # devuelve el sistema a la ingesta manual sin revertir codigo ni migracion
    # (`queue-arq` §cron-de-sync-de-drive-apagado-por-defecto-y-sin-solapamiento).
    drive_sync_enabled: bool = False
    # Degrada la verificacion del link a ADVERTENCIA sin bloquear el guardado.
    # El default MUST ser bloquear (`api-endpoints`
    # §put-carpetas-vincula-o-cambia-el-link-de-drive). Con `false`, una carpeta
    # puede quedar `drive_link IS NOT NULL AND drive_id IS NULL`, que es el
    # mismo estado "vinculado legacy, no sincronizable" que D13 ya define para
    # los links preexistentes a esta migracion.
    drive_link_validation_enforced: bool = True

    # CAPACIDAD, y de UNA sola cosa: el barrido cross-tenant de cursores que el
    # cron hace al empezar cada tick. Conecta como `mobeats_drive_sync`, el
    # unico rol con la policy angosta de D20 (`drive_sync_read_cursors`).
    #
    # VACIO POR DEFECTO, mismo precedente que `reconciler_database_url`: el rol
    # nace NOLOGIN, asi que un entorno sin cablear es el estado esperado y el
    # cron se auto-deshabilita en vez de fallar cada quince minutos.
    #
    # NO GATEA LA SINCRONIZACION INICIAL, y la distincion es la razon de que
    # esta setting exista separada de `drive_sync_enabled`: el job inicial
    # recibe su `org_id` en el payload, asi que no lee cursores de nadie mas y
    # no tiene nada que pedirle a este rol. Gatearlo aca apagaria el disparador
    # de baja latencia en todo entorno donde solo la mitad de la API esta
    # cableada, y la carpeta quedaria `pendiente` esperando a un cron que
    # tampoco corre.
    #
    # CAPACIDAD NO ES POLITICA. Usar la ausencia de este DSN como palanca de
    # rollback fue exactamente el medio flag de D20: el `PUT` encola por
    # `ArqQueueAdapter` (Redis) y no consulta ningun DSN de Postgres, asi que
    # con el DSN vacio el cron quedaba inerte y el alta SEGUIA encolando. La
    # palanca es `drive_sync_enabled`, que apaga los dos disparadores.
    drive_sync_database_url: str = ""

    # Identidad de la federacion (WIF) que el adapter de Drive usa para
    # impersonar la service account de solo lectura. NINGUNO de estos campos es
    # material de clave: la federacion no monta ningun secreto nuevo, que es
    # justamente la propiedad que el test negativo del chart protege. Por eso
    # viven en el ConfigMap y no en un Secret.
    #
    # VACIOS POR DEFECTO A PROPOSITO, con el precedente de
    # `reconciler_database_url`: un entorno sin cablear es el estado esperado.
    # Un entorno asi falla como `DriveCredentialError` en la primera llamada
    # --"nosotros estamos rotos", 503-- y NUNCA como `DriveNotFound`, que
    # habria dicho "tu carpeta no existe" sobre una carpeta perfectamente sana.
    drive_wif_project_number: str = ""
    drive_wif_pool_id: str = ""
    drive_wif_provider_id: str = ""
    drive_service_account_email: str = ""

    # --- Techos del motor de sync (D16 / D24 / resolucion de ancestros) ------ #
    # Los agrega el cluster D porque el motor no corre sin ellos; 2.44 (cluster
    # F) NO los vuelve a declarar, agrega solo `DRIVE_SYNC_DATABASE_URL`.
    #
    # TECHO SOBRE LA PROFUNDIDAD DE COLA EN VUELO, no sobre lo despachado por
    # corrida: `max(0, DRIVE_SYNC_MAX_IN_FLIGHT - profundidad_actual)`. Un techo
    # por corrida no acota nada si las corridas se apilan -- con `max_jobs = 1`
    # el tick siguiente agrega mas sobre una cola que no drenó y R5 vuelve por
    # la puerta de atras.
    #
    # EL 20 SIGUE SIN MEDICION, Y LA TAREA 4.6 CERRO SIN MEDIRLO.
    #
    # No es un olvido: el numero que hace falta es el p95 del tiempo POR
    # DOCUMENTO de la cadena completa -- bajada real de Drive, parseo, chunking
    # y EMBEDDING --, y el costo ahi lo domina el embedding, no el sync.
    # Medirlo exige la unidad de prueba de Tekiio con un corpus representativo y
    # el worker apuntando a un servicio de embeddings real; ninguna de las dos
    # cosas existio en este ciclo (la unidad ni siquiera tenia nativos de
    # Google, ver R3). Medirlo con `FakeDrive` y un embedding determinista daria
    # un numero que no describe nada, y una autoestimacion es indistinguible de
    # una medicion para quien lea este archivo despues.
    #
    # Lo que SI esta fijado por test es la INVARIANTE que el valor tiene que
    # seguir cumpliendo contra `reconcile_stale_after_seconds`
    # (`tests/unit/test_drive_sync_ceiling_invariant.py`), calculada sobre un
    # p95 SUPUESTO de 60 s con margen 2x. Cuando exista la medicion, se
    # reemplaza ahi el supuesto y el test dice si este 20 sigue siendo legal.
    drive_sync_max_in_flight: int = 20

    # Techo de saltos de la resolucion de ancestros, y tambien de profundidad
    # del BFS del listado inicial (Q6). Existe para que un ciclo o una jerarquia
    # patologica no cuelgue la corrida; no es una cota de correccion.
    drive_sync_max_ancestor_hops: int = 10

    # Intentos de la sincronizacion inicial contra el lock del corpus (D24),
    # con backoff exponencial y jitter. El numero NO es load-bearing justamente
    # porque no es la unica red: agotados los intentos la carpeta queda
    # `pendiente` y el cron la retoma, asi que el peor caso es un tick de
    # demora, no una carpeta sin sincronizar.
    drive_sync_lock_retries: int = 5

    # --- bitacora de sync de Drive (drive-sync-event-log, D9/D4) ------------ #
    # La UNICA palanca de rollback del log, y deliberadamente no un
    # `try/except` alrededor del emisor (D9): un `except` pierde eventos
    # exactamente cuando algo anda mal, que es cuando alguien los lee, y ademas
    # solo se podria testear inyectando el fallo que el propio diseno sostiene
    # que no puede ocurrir. Apagado ⇒ cero filas y la corrida termina igual, que
    # es una afirmacion que SI se puede escribir como test.
    #
    # Default `True` y no `False`: a diferencia de `drive_sync_enabled`, esto no
    # habilita ninguna capacidad nueva ni hace una sola llamada de red — apaga
    # la observabilidad de una capacidad que ya corre. Un default apagado
    # dejaria la bitacora inerte en produccion con todos los tests en verde, que
    # es el defecto D25 ya corrigio una vez con la palanca a medias.
    drive_sync_event_log_enabled: bool = True

    # El tamano de pagina del listado por keyset (D4) y su TECHO. Son dos
    # settings y no una porque contestan preguntas distintas: la primera es lo
    # que la pantalla pide cuando el cliente no dice nada, la segunda es lo que
    # un cliente no puede pasarse por mas que lo pida. Sin el techo, un `limit`
    # grande convierte la tabla mas grande del sistema en una sola respuesta.
    drive_sync_event_page_size: int = 50
    drive_sync_event_page_max: int = 200

    # --- Identidad pre-GUC (identity-authz-and-areas, design §4) ------------- #
    # Conecta como `mobeats_identity` — el rol que resuelve `email -> (user_id,
    # org_id, status)` ANTES de que exista un GUC de org que setear (huevo y
    # gallina: para leer la fila que da el org_id, hace falta el org_id).
    # A DIFERENCIA de `reconciler_database_url`, un valor VACÍO es un error de
    # arranque, no un default silencioso (R3): este rol está en el camino
    # caliente de CADA request protegido desde el día en que esta migración se
    # aplica, mientras que el reconciler puede quedar inerte indefinidamente.
    #
    # El default es VACÍO y `_require_identity_database_url` lo rechaza. Antes
    # había acá un DSN hardcodeado con la password de dev, lo cual hacía que el
    # caso vacío fuera inalcanzable: el comentario prometía un error de arranque
    # que las líneas siguientes volvían imposible. Quien lo setea:
    # `IDENTITY_DATABASE_URL` en el Secret `mobeats-kb-app-secret`
    # (charts/mobeats-kb/templates/secrets.yaml) y, para migraciones, el env del
    # Job de Alembic (charts/mobeats-kb/templates/migration-job.yaml) — `env.py`
    # construye TODO el objeto Settings, incluso cuando no toca este rol.
    identity_database_url: str = ""

    # Cuanto tiempo sin tocar convierte a una fuente no-terminal en huerfana.
    # 7200s = 2h, MAS estricto que el piso de 1h que la propia policy impone: el
    # piso es el limite de seguridad contra un llamador con bugs, esto es el
    # umbral operativo. Cualquier valor por debajo del piso no ve ninguna fila.
    #
    # Holgado a proposito contra `job_timeout` (1800s): un job que bloquea el
    # event loop puede pasarse del timeout —lo vimos, 8h29m— y marcarlo fallido
    # mientras sigue vivo es un badge equivocado transitorio, pero evitable.
    reconcile_stale_after_seconds: int = 7200

    # --- Ollama embeddings (B4.1) -------------------------------------------- #
    # Swap local (in-cluster mobeats-kb-ollama) ↔ AWS (SageMaker / managed Ollama)
    # by changing OLLAMA_BASE_URL in the ConfigMap — zero code changes (design §8, D7).
    ollama_base_url: str = "http://mobeats-kb-ollama:11434"
    # BGE-m3 is 1024 dims (D1 — NOT 768, that was a copy-paste from BGE-base/large).
    embedding_model: str = "bge-m3"
    # HTTP timeout for embed_batch calls (D7: aggressive, rollback-on-timeout).
    ollama_timeout_seconds: int = 30
    # Embedding provider switch (B8): "ollama" (default, local bge-m3, free) | "bedrock"
    # (Cohere Embed Multilingual v3 on Amazon Bedrock, pay-per-use, AWS-native — NO Ollama
    # node group running 24/7). Both are 1024-dim → the pgvector(1024) index is unchanged.
    # The composition root (get_embedding_adapter) and the worker startup branch on this.
    embedding_provider: str = "ollama"
    # Chat/instruct model for the OllamaLLMAdapter (LLM_PROVIDER=ollama). Must be pulled
    # in Ollama (e.g. `ollama pull qwen2.5`). Distinct from embedding_model (bge-m3).
    ollama_chat_model: str = "qwen2.5"
    # HTTP timeout for Ollama chat generation. Generous — CPU inference is slow and the
    # cold first token can take tens of seconds (distinct from the 30s embedding timeout).
    ollama_chat_timeout_seconds: int = 300

    # --- Frontend CORS origin (B6 — additive) -------------------------------- #
    # Allow the frontend dev server (http://localhost:3000) by default.
    # In production, override with FRONTEND_ORIGIN pointing to the real domain.
    # See design §7 and AD-B6-6.
    frontend_origin: str = "http://localhost:3000"

    # --- Anthropic / LLM (B5.1) ---------------------------------------------- #
    # ``anthropic_api_key`` is OPTIONAL: required ONLY when ``llm_provider`` is
    # "claude" — the composition root ``get_llm_adapter`` enforces that. With
    # ``llm_provider="ollama"`` the app runs with no Anthropic account at all.
    # In production set it via the K8s Secret ``mobeats-kb-anthropic-secret`` /
    # ``ANTHROPIC_API_KEY``. ``SecretStr`` ensures the value is never logged.
    anthropic_api_key: SecretStr | None = None
    # Model to use for generation. Swap to a newer model by changing this env var
    # only — zero code changes (design §2 D-llm, swappable to Bedrock).
    llm_model: str = "claude-sonnet-4-6"
    # Maximum tokens in the LLM response. Overridable per request in generate().
    llm_max_tokens: int = 2048
    # LLM provider switch: "claude" (default, Anthropic) | "ollama" (free, local) |
    # "vertex_gemini" (Google Vertex AI Gemini, billed via GCP — no Anthropic account) |
    # "bedrock" (Claude on Amazon Bedrock, AWS-native, auth via IAM/IRSA — no API key).
    # The composition root (get_llm_adapter) branches on this.
    llm_provider: str = "claude"

    # --- Amazon Bedrock / Claude (LLM_PROVIDER=bedrock, B8 / AWS) ------------- #
    # Claude served through Amazon Bedrock. Speaks the SAME Anthropic Messages API
    # as the direct Anthropic path, so it reuses the Claude adapter shape via
    # AsyncAnthropicBedrock. Authentication is the AWS credential chain (IRSA on
    # EKS / instance profile / AWS_PROFILE locally) — NO API key. The pod's IAM
    # role needs bedrock:InvokeModel (+ ...WithResponseStream for stream_with_usage()).
    #   BEDROCK_REGION   : AWS region serving the model (e.g. "us-east-1").
    #   BEDROCK_MODEL_ID : Bedrock model id / inference profile. Override per the
    #                      models enabled in your account ("request model access").
    #                      For Claude 4.x use a regional inference profile such as
    #                      "us.anthropic.claude-sonnet-4-...". The default targets
    #                      Claude 3.5 Sonnet v2 (stable, widely available).
    bedrock_region: str = "us-east-1"
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    # Optional cheaper "fast" model for the high-volume nodes (query_analyzer + generator).
    # When set (provider=bedrock), those nodes run on this model (e.g. Claude Haiku 4.5)
    # while the validator stays on bedrock_model_id (the strict safety-net). None → no
    # split: every node uses bedrock_model_id (zero cost/behaviour change). See
    # get_fast_llm_adapter + build_graph per-node wiring.
    #   BEDROCK_FAST_MODEL_ID : e.g. "us.anthropic.claude-haiku-4-5"
    bedrock_fast_model_id: str | None = None
    # Embedding model on Bedrock (EMBEDDING_PROVIDER=bedrock). Cohere Embed Multilingual v3
    # is 1024-dim (matches bge-m3 → no pgvector change) and strong in Spanish. The pod's IAM
    # role needs bedrock:InvokeModel; enable "model access" for Cohere in the Bedrock console.
    bedrock_embedding_model: str = "cohere.embed-multilingual-v3"

    # --- Google Vertex AI / Gemini (LLM_PROVIDER=vertex_gemini) --------------- #
    # Gemini served through Vertex AI, authenticated with a GCP service account.
    # Billing goes through GCP — no Anthropic credits needed.
    #   GCP_PROJECT_ID : GCP project hosting Vertex (e.g. "atlantic-dev-465423").
    #   GCP_REGION     : Vertex region (e.g. "us-central1").
    #   GCP_MODEL_ID   : Gemini model id (e.g. "gemini-2.5-flash").
    #   GCP_KEY_BASE64 : base64 of the service-account JSON key. SecretStr → never logged.
    #                    When unset, the client falls back to ADC (gcloud auth ...).
    gcp_project_id: str = ""
    gcp_region: str = "us-central1"
    gcp_model_id: str = "gemini-2.5-flash"
    gcp_key_base64: SecretStr | None = None

    # --- OpenSearch (B4.5) --------------------------------------------------- #
    # opensearch-master is the default Service name from the OpenSearch chart
    # (confirmed in values-local.yaml: opensearch.enabled=true).
    opensearch_url: str = "http://opensearch-master:9200"
    # B8 / AWS: managed OpenSearch is HTTPS-only + IAM. Defaults = local plaintext
    # (security.disabled). In AWS (values-dev) set OPENSEARCH_USE_SSL=true,
    # OPENSEARCH_AUTH_MODE=sigv4, OPENSEARCH_AWS_REGION=us-east-1 — auth via the
    # pod's IRSA role (SigV4, boto default chain, NO static keys). Same swap-by-config
    # pattern as the S3 adapter. See b8-pre-deploy-checklist #10.
    opensearch_use_ssl: bool = False
    opensearch_auth_mode: str = "none"  # none (local) | sigv4 (AWS managed domain)
    opensearch_aws_region: str = "us-east-1"

    # --- OpenTelemetry / observabilidad (B7) --------------------------------- #
    # OTEL_ENABLED=false desactiva TODO el bootstrap (rollback nivel 1 + tests sin
    # colector). configure_otel() hace short-circuit en la primera línea.
    otel_enabled: bool = False
    # Endpoint OTLP gRPC del collector (puerto 4317, AD-B7-4). El ConfigMap K8s usa
    # el nombre estándar OTEL_EXPORTER_OTLP_ENDPOINT → alias aquí.
    otel_otlp_endpoint: str = Field(
        default="http://mobeats-kb-otel-collector:4317",
        validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT",
    )
    # service.name del Resource. Difiere por deployment (api/worker/rag) → en K8s
    # llega como env inline OTEL_SERVICE_NAME por workload (AD-B7-7).
    otel_service_name: str = Field(
        default="mobeats-kb-api",
        validation_alias="OTEL_SERVICE_NAME",
    )
    # deployment.environment del Resource (local / aws / test). Reutiliza APP_ENV.
    environment: str = Field(
        default="local",
        validation_alias="APP_ENV",
    )
    # Nivel del logger root configurado por `configure_logging()` (capability
    # logging-bootstrap, distinta de configure_otel pero mismo bloque de Settings
    # de bootstrap de observabilidad por convención). Default "INFO" — coincide
    # con el default de `arq` y de `uvicorn`, así los tres namespaces se
    # comportan igual sin configuración adicional. Sin alias explícito: env var
    # derivada del nombre de campo, `LOG_LEVEL`.
    #
    # AUDITORIA: la linea `admin_role_changed` (logger `mobeats_kb.audit`) se
    # emite en INFO. Subir `LOG_LEVEL` a WARNING o mas la apaga en silencio, y es
    # el unico rastro de quien dio o quito el rol de administrador. Formato en
    # `docs/setup/auth-access.md` §5.
    log_level: str = "INFO"

    # --- Object storage / S3 (B3.5) ----------------------------------------- #
    # Swap MinIO (local/dev) <-> AWS S3 (production) by changing these values only.
    # Code path: endpoint_url=None → aioboto3 targets AWS S3 real; str → MinIO.
    # Local: set STORAGE_ENDPOINT_URL=http://mobeats-kb-minio:9000 via ConfigMap
    #        (same pattern as DATABASE_URL/REDIS_URL — no hardcoded URL in code).
    # Production AWS: omit STORAGE_ENDPOINT_URL → None → boto uses default S3 endpoint.
    # IAM/IRSA: omit STORAGE_ACCESS_KEY/STORAGE_SECRET_KEY → None → boto default chain.
    storage_endpoint_url: str | None = None
    storage_access_key: str | None = None
    storage_secret_key: str | None = None
    storage_region: str = "us-east-1"
    storage_bucket_raw: str = "mobeats-kb-raw"

    # --- Upload cap (web-source-upload-and-delete, D7/I-1) ------------------- #
    # Enforced by a BOUNDED READ of the raw ASGI stream in the upload router —
    # never by trusting the client-declared Content-Length (design §D7). Default
    # 25 MiB (26_214_400 bytes). Read INLINE via get_settings() in the router
    # (MF-13) — tests/conftest.py already clears the get_settings lru_cache
    # (autouse), so `monkeypatch.setenv("UPLOAD_MAX_BYTES", "512")` works with
    # zero extra fixture plumbing.
    upload_max_bytes: int = 26_214_400

    # --- Delete row-lock wait bound (web-source-upload-and-delete, D6/CF-2) -- #
    # Fence B (ChunkRepositoryPort.is_source_deleted(lock=True)) holds a
    # FOR UPDATE row lock through the tail of a concurrent ingest transaction
    # (embeddings + the OpenSearch index loop) — Postgres row locks block
    # INDEFINITELY by default. SQLASourceRepository.soft_delete() sets this as
    # a per-transaction `SET LOCAL lock_timeout` (never session-global) before
    # its UPDATE; exceeding it raises SourceLockTimeoutError, which the DELETE
    # router maps to 409 (distinct from D13's 500). Default 5s.
    delete_lock_timeout_ms: int = 5000

    # --- OOXML decompression bound (ingest-markdown-json-and-decompression-bound,
    # design.md D1/D4, closes RISK-002-CAP) ------------------------------------ #
    # Cumulative-across-members cap on bytes ACTUALLY produced while inflating a
    # zip-container (DOCX and PPTX; XLSX uses its own xlsx_max_decompressed_bytes). Flat
    # bytes, not a ratio — a ratio cap is arithmetically dilutable (design.md D1).
    # Default 100 MiB = 4x upload_max_bytes; measured worst-case legitimate
    # expansion at the time of writing (46.4x on a text-heavy DOCX, 3.11 MiB
    # absolute) left ~32x headroom. That ~32x figure is a SNAPSHOT, not a
    # guarantee — tests/unit/test_ooxml_expansion_headroom.py (MG-1)
    # re-measures the corpus live on every run and asserts only that headroom
    # stays >= 4x (the MG-1 minimum); it does not assert or guarantee 32x. If
    # the corpus regresses below 4x headroom, MG-1 fails and the default here
    # must be revisited.
    # Settings (not a module constant) for testability: tests/conftest.py already
    # clears the get_settings lru_cache (autouse), so
    # monkeypatch.setenv("OOXML_MAX_DECOMPRESSED_BYTES", "4096") shrinks the cap
    # with zero fixture plumbing — otherwise the bound's own tests would need
    # 100 MiB fixtures to cross it.
    ooxml_max_decompressed_bytes: int = 104_857_600
    # A byte cap alone does not stop a zip with millions of zero-byte entries,
    # each of which still allocates a decompressor. Real DOCX packages hold
    # ~10-20 parts plus one per embedded medium — 1024 is generous headroom.
    ooxml_max_members: int = 1024

    # --- JSON ingestion memory bound (ingest-json-source-type, design.md D1/D4/D5) --- #
    # Four independent caps, one per enumerated allocation site (json.loads' own
    # tree, flatten-time prefix construction, leaf count, output bytes) — the root
    # defect of a prior attempt was budgeting only the VISIBLE costs (leaves,
    # output) instead of enumerating every allocation. See design.md D4 for the
    # full re-derivation table and D5 for the 300 MiB declared ceiling arithmetic
    # these five values are jointly re-derived from (NOT independently chosen).
    #
    # Pre-parse cap: json.loads materialises the WHOLE parse tree before any
    # budget below can see it — and NEITHER json_max_depth NOR any
    # FlattenBudget counter can bound that cost, because json_max_depth is
    # only checked in `_flatten`, which runs strictly AFTER json.loads has
    # already built the entire tree (review Unit 1, RISK-001: the guard that
    # would bound nesting lives downstream of the cost it was assumed to
    # bound).
    #
    # The worst-case amplification is a STRUCTURAL ceiling, not a measured
    # empirical maximum — this distinction matters because the previous two
    # values in this field's history (25 MiB, then 8 MiB) were each set by
    # measuring the shapes someone thought to try, and each was defeated by a
    # shape nobody had tried. The cheapest possible JSON container is a
    # nested empty list: `[` + `]` = 2 raw bytes, paying NO separator (unlike
    # a flat sibling array, where every element after the first pays a `,`).
    # CPython allocates a real list object per level regardless:
    # `sys.getsizeof([[]])` = 64 bytes for the header + one item slot alone.
    # The ratio of those two numbers — not any single tried payload — is the
    # ceiling: measured directly (a chain of ~990-level single-element list
    # nesting, repeated as array siblings to fill the input cap) at 44.97x,
    # peak 282,819,327 bytes (269.7 MiB) at THIS cap. The prior 25.1x figure
    # (`[[0],[0],...]`, a SIBLING-heavy shape) was real but was never the
    # structural worst case — nesting was simply never in that corpus.
    #
    # 6 MiB is chosen so `6_291_456 x ~45 = 283_115_520 B = 270.0 MiB` stays under the D5
    # 300 MiB ceiling with ~30 MiB of margin; the previous 8 MiB
    # (`8_388_608 x ~45 = 377_487_360 B = 360.0 MiB`, measured) does not — see
    # tests/unit/test_json_memory_ceiling.py's `nested-lists-deep-990` case,
    # which fails at the old 8 MiB value and passes at this one.
    json_max_input_bytes: int = 6_291_456
    # Depth guard: checked ON ENTRY to a container, before descending. Reachable
    # independent of the other caps — 1-byte keys at depth 100 charge only ~10 KB
    # of prefix, far under json_max_prefix_bytes, so the prefix cap alone cannot
    # replace this guard for a narrow-but-deep document. NOTE: this guard is
    # NOT a defense against the json_max_input_bytes derivation above — it
    # only ever runs post-json.loads, on the ALREADY-BUILT tree (RISK-001).
    json_max_depth: int = 100
    # Lowered from a prior 1,000,000 (design.md D4): `[0,0,...]`-shaped input at
    # the 6 MiB cap can reach at most 3,145,727 leaves (`2n+1` bytes per
    # leaf), so 500,000 stays reachable while fitting the D5 ceiling budget
    # (64 B/leaf x 500,000 = ~30.5 MiB of flatten-time leaf/str overhead).
    json_max_leaves: int = 500_000
    # Lowered from a prior 26_214_400 (design.md D4): originally re-coupled to
    # 2x the input cap that shipped at the time (8_388_608) rather than the
    # now-stale upload_max_bytes — a JSON document cannot legitimately need to
    # produce much more flattened text than twice its own raw size. Left
    # UNCHANGED by review Unit 1's json_max_input_bytes correction: this cap's
    # own reachability and D5 ceiling contribution (below) are fixed numbers,
    # not derived at runtime from json_max_input_bytes, so lowering the input
    # cap does not by itself require moving this one; it is simply no longer
    # an exact 2x of the CURRENT input cap. Counted twice in the D5 ceiling
    # (rendered lines list + the final "\n".join(...) duplicate) = 32 MiB.
    json_max_output_bytes: int = 16_777_216
    # New cap (design.md D2/D3): charges the projected UTF-8 byte length of every
    # recursively-constructed key-path prefix AS IT IS BUILT — closes the
    # escalated defect where prefix construction amplified input by (D+1)/2 =
    # 50.5x at depth 100 with NEITHER json_max_leaves (1 leaf) nor
    # json_max_output_bytes (output <= input for that shape) able to see it. Set
    # to 2x json_max_output_bytes because legitimate deep-but-narrow documents
    # can legitimately charge up to ~D/2 x their own output bytes.
    json_max_prefix_bytes: int = 33_554_432
    # NOTE (updated by review Unit 1, RISK-001): design.md D5's 300 MiB
    # declared ceiling is a per-shape MAXIMUM across four INDEPENDENT
    # worst-case shapes — never a SUM for one request, because no single
    # shape maximizes all four terms at once. The nested-list shape that
    # maximizes the json.loads-tree term (269.7 MiB = 282_819_327 B at this 6 MiB cap) has
    # ZERO leaves/output bytes/prefix bytes; the many-tiny-leaves shape that
    # maximizes the leaf/str term (~30.5 MiB) has a near-input-sized tree,
    # not an amplified one. The output-text/join-duplicate (32 MiB) and live
    # prefix-bytes (32 MiB) terms are each independently reachable maxima for
    # yet other shapes. Every term individually stays <= 314_572_800; this is
    # asserted PER-SHAPE (never summed) directly in
    # tests/unit/test_json_memory_ceiling.py's corpus, not a Settings field.

    # --- XLSX ingestion memory bound (ingest-xlsx-source-type, design.md D4/D5,
    # revision 3 post-4R-review) ------------------------------------------------- #
    # Seven caps (6 original + 1 new, task 4R-BLOCKER-3), derived from measured
    # tracemalloc slopes in reference/measurements.md, re-derived after
    # APPENDIX M6 proved the shared-strings load peak and the row/output
    # iteration peak are DISJOINT (overlap fraction -0.0013), not additive.
    # The declared 300 MiB ceiling (test_xlsx_memory_ceiling.py) is a max()
    # over TWO branches, each now carrying an additive manifest-parsing term M:
    #   max( 6.745*S + F + M ,                              <- branch 1: load
    #        2.667*S + F + 485*R + 2*O + 131_072 + M )       <- branch 2: iteration
    # where S/R/O are three of the caps below that appear in the arithmetic
    # (shared-strings bytes, rows, output bytes), F is load_workbook's ~2 MiB
    # fixed overhead, and M is xlsx_max_content_types_bytes's own worst-case
    # contribution (see that field's comment for the derivation and the
    # updated branch-2 total/margin this displaces). See design.md D5 for the
    # full per-term table.
    #
    # STANDING CONDITION (D5): this entire derivation assumes openpyxl's
    # shared-strings/row reader (`openpyxl.xml.functions.iterparse`) runs on
    # the CPython stdlib xml.etree.ElementTree backend (via defusedxml), not
    # lxml. tests/unit/test_xlsx_bounds.py's backend-guard test enforces this
    # (task 9.3) — if it ever fails, EVERY value below must be re-measured
    # before being trusted again.
    #
    # Governed zip read (bytes ACTUALLY produced by chunked .read(), never
    # ZipInfo.file_size): the M5 reference profile (220,000 rows x 12 cols)
    # compresses at 46.8 B/row -> 10,296,000 B; 12 MiB admits it with 1.22x
    # headroom. Tighter than the global upload_max_bytes, wired through
    # _FORMAT_MAX_BYTES (RESIL-001 precedent, same as json_max_input_bytes).
    xlsx_max_upload_bytes: int = 12_582_912  # 12 MiB
    # XLSX-specific — replaces DOCX's ooxml_max_decompressed_bytes for THIS
    # format only. Max expanded bytes of a workbook passing every object cap:
    # S (6,291,456) + max rendered cells (3,050,403) x worst measured 48.8 B
    # of worksheet XML per cell (148,859,666) + ~1,000,000 for styles/rels/
    # theme = 156,151,122 B (148.9 MiB), rounded up to 176 MiB — the 18.2%
    # gap is deliberate headroom for styles-heavy workbooks (NOT MEASURED).
    xlsx_max_decompressed_bytes: int = 184_549_376  # 176 MiB
    # Shared-strings materialisation, charged BEFORE load_workbook
    # (xlsx_bounds.assert_shared_strings_within_bounds, design.md D1/D7).
    # Unchanged from revision 1: two measured coefficients now apply, one per
    # ceiling branch above — peak 6.745x (branch 1) and retained 2.667x
    # (branch 2) of this cap's bytes, both reproduced at cap size on an
    # independently-built fixture (M6a). Admits 314,572 unique 4-char or
    # 112,347 unique 40-char strings (20 B / 56 B of XML per string, measured).
    xlsx_max_shared_strings_bytes: int = 6_291_456  # 6 MiB
    # 4R review BLOCKER 3: [Content_Types].xml itself was read whole and
    # DOM-parsed with NO byte cap and NO element cap before this field
    # existed — archive_bounds' cumulative-across-members cap does not stop
    # ONE member (this manifest) from consuming the entire
    # xlsx_max_decompressed_bytes budget while deflating to a tiny
    # compressed size. xlsx_bounds.assert_shared_strings_within_bounds now
    # reads [Content_Types].xml under a governed CHUNKED read capped here,
    # AND an incremental element cap reusing ooxml_max_members (a manifest
    # can never legitimately need more Override entries than the zip has
    # members) — see xlsx_bounds.py's module docstring for the full
    # mechanism. Derivation: a legitimate manifest needs at most
    # ooxml_max_members (1024) Override entries; the longest realistic
    # entry (a worksheet Override, PartName + ContentType) measures 139
    # bytes, so 1024 such entries = 142,336 B; 524,288 (512 KiB) admits that
    # with 3.68x headroom, while remaining four orders of magnitude below
    # the 176 MiB decompressed-bytes cap the attack shape would otherwise
    # ride to. Measured: a legitimate 1024-entry manifest of this shape
    # costs 252,566 B (0.2409 MiB) of tracemalloc peak through this bounded
    # path, 3 independent fresh-process trials, byte-identical — see
    # reference/measurements.md APPENDIX M8 for the instrument and full
    # reproduction. The M term below rounds this UP conservatively to
    # 1,000,000 B for the ceiling arithmetic. See
    # test_xlsx_memory_ceiling.py's
    # test_oversized_manifest_is_rejected_before_its_peak_can_grow for the
    # OVER-cap manifest driven through the SAME code path, confirming it is
    # rejected before that peak can grow further — this citation was FALSE
    # (the test did not exist) until the 4R review's scoped-fix-validator
    # caught it (SCOPED-001); it is true now.
    #
    # CAVEAT (SCOPED-002, NOT closed by measurement — see APPENDIX M8's own
    # "NOT MEASURED" section): this M8 figure covers ONLY the flat,
    # 2-level-deep legitimate shape. The element cap counts every element
    # at any depth (xlsx_bounds.py's `_resolve_shared_strings_part_name`),
    # so the SAME 1024-element budget spent on deeply-nested wrapper
    # elements instead of flat Override entries has NOT been separately
    # measured — a reviewer's inferential estimate puts that worst case
    # nearer ~10 MB (eroding branch 2's margin from 6.418% to ~3.6%). The
    # declared M below is therefore a FLOOR for the measured legitimate
    # shape, not a proven bound for every shape the element cap admits.
    xlsx_max_content_types_bytes: int = 524_288  # 512 KiB
    # Actually-iterated row cap (ProjectionBudget.charge_row, charged BEFORE
    # any value in the row is rendered — regardless of whether C1 renders it,
    # so the cap does not depend on a projection detail to stay safe).
    # Post-M6 value: worst measured absolute per-row peak 432.3 B/row (M2b's
    # ht="15" customHeight="1" s="0" customFormat="1" variant, deliberately
    # kept over M6b's own 397.3 B/row measurement) + 50 B/rendered-line (41-byte
    # str header + 8-byte list slot) = 485 B/row. NOT the ~250,000 D6 itself
    # predicted: rows and output are coupled (each row adds one rendered line
    # to the 2*O term), so the real exchange rate is 1,238.54 B/row, not 485 —
    # see design.md D6 for the corrected derivation. 220,000 rows keeps
    # branch 2's total inside the 300 MiB ceiling with 6.418% margin
    # (revision 3, post-4R-review — see xlsx_max_content_types_bytes's own
    # comment below for the additive M term this margin already accounts
    # for; this was 6.74% pre-M and must not be quoted stale).
    xlsx_max_rows: int = 220_000
    # Bounds BOTH the D3 column-padding attack (a declared A1:XFD1048576
    # dimension pads every emitted row to 16,384 values) and the row-index
    # gap attack (1,048,576 rows synthesised from 496 bytes of XML) — these
    # are allocation-TRAFFIC attacks, not peak-memory attacks, so this cap is
    # unchanged from revision 1. Peak contribution is one padded row tuple:
    # 8 B x 16,384 (the format's own column ceiling) = 131,072 B (the
    # ceiling's trailing term). For POPULATED cells xlsx_max_output_bytes
    # fires first (at 3,050,403 rendered cells); this cap is the only one
    # that sees None-padded slots, which render to nothing under C1.
    xlsx_max_cells: int = 8_000_000
    # ProjectionBudget.charge_output, charged per rendered LINE, never the
    # joined whole (design.md D5 — the whole-output UTF-8 encode is
    # deliberately excluded; parse() returns str and never encodes the
    # joined result). Measured C1 output 330.5 B/line at 12 columns => the
    # reference profile needs 72,710,000 B; 80 MiB was revision 1's 1.15x
    # headroom. Now counted TWICE in the ceiling (2*O: rendered-lines list +
    # the "\n".join(...) duplicate) = 160 MiB of branch 2's total. Moved
    # mechanically alongside xlsx_max_rows per D6's corrected 376.77 B/line
    # exchange rate (1.14x the 330.5 B/line headroom factor, preserved).
    xlsx_max_output_bytes: int = 83_886_080  # 80 MiB
    # NOTE (design.md D5, revision 3): the 300 MiB declared ceiling
    # (test_xlsx_memory_ceiling.py, 314_572_800 B) is a max() over the TWO
    # branches in the comment block above, checked PER SHAPE — never a sum.
    # At the shipped caps branch 2 (iteration) out-weighs branch 1 (load) by
    # 6.60x, so branch 2 is the usual binding constraint EXCEPT for a
    # large-shared-strings/few-row workbook (M1's 4,700,000-string, 2-row
    # shape), which is precisely why the ceiling test carries a dedicated
    # branch-1-binding corpus entry (task 7.2) — a ceiling test that only
    # exercises ordinary/dense workbooks would pass VACUOUSLY, never
    # touching branch 1's coefficient.
    #
    # REVISION 3 (4R review BLOCKER 3): a new additive term M
    # (xlsx_max_content_types_bytes's worst-case contribution, measured
    # 252,566 B at 1024 elements — reference/measurements.md APPENDIX M8 —
    # rounded conservatively to 1,000,000 B / 1 MiB for the ceiling
    # arithmetic — see that field's own comment) is now ADDED to both
    # branches, NOT silently absorbed into the existing margin. Branch 2's
    # total moves from 293,382,545 B (279.79 MiB) to 294,382,545 B
    # (280.74 MiB); margin moves from 21,190,255 B (6.74%) to 20,190,255 B
    # (6.418%) — reported explicitly, per the reviewing agent's own
    # instruction. M is disjoint from S/R/O in the SAME sense M6 proved
    # for the load/iteration split (it is fully paid and released BEFORE
    # `load_workbook` is ever called, well before either branch's dominant
    # allocations begin) — but that disjointness has NOT been separately
    # re-verified with M6-level rigour, so it is added ADDITIVELY here as
    # the conservative choice rather than asserted disjoint on reasoning
    # alone.
    #
    # Name shape of every XML part openpyxl reads (xlsx-forma-nombres, backlog
    # S-07): the same three caps as PPTX's, applied by the shared guard
    # (infrastructure/parsers/xml_shape_guard.py) to the bytes BEFORE any parser
    # sees them. openpyxl parses shared strings and worksheets with expat via
    # defusedxml, which keeps every distinct expanded name {uri}local alive for
    # the whole part (measured: a 0.13 MiB sharedStrings.xml with a 128 KiB URI
    # x 400 names peaked at 101 MiB), and every other part (manifest, workbook,
    # rels, styles) with lxml, whose duplicate-attribute check is quadratic in
    # the attributes of one tag (40,000 attributes: 13.8 s). Values measured on
    # 41 real workbooks (2026-10-27): URI 75 chars, expanded name 99, 142
    # distinct names, 719-byte start tag. Kept equal to the pptx_* values.
    #
    # Bytes of ONE markup tag; a part holding a NUL byte is rejected too (expat
    # auto-detects UTF-16 from it, and the tag count reads UTF-8).
    xlsx_max_tag_bytes: int = 65_536  # 64 KiB
    # Characters of a namespace URI (checked when DECLARED, before any name uses
    # it) and of an expanded name {uri}local or a prefix.
    xlsx_max_xml_name_chars: int = 256
    # Distinct names held for the whole part: element and attribute names,
    # namespace prefixes and URIs.
    xlsx_max_part_distinct_names: int = 4_096

    # --- XLS ingestion memory bound (ingesta-xls, spec xls-ingestion-memory-bound) --- #
    # Legacy BIFF5/8 workbooks read with xlrd==2.0.2. BIFF is not compressed,
    # so there is no zip-bomb layer; xlrd materializes a whole worksheet before
    # the parser sees its first row, and loads the shared-string table while
    # opening the workbook. The four caps equal to XLSX are their OWN fields,
    # not aliases, so the two formats can diverge without touching XLSX.
    #
    # Same value as xlsx_max_upload_bytes. 12 MiB of uncompressed BIFF holds
    # less content than 12 MiB of .xlsx; this cap is what bounds the SST size
    # and the open time. Wired through _FORMAT_MAX_BYTES.
    xls_max_upload_bytes: int = 12_582_912  # 12 MiB
    # Same value as xlsx_max_rows, so both spreadsheet formats admit the same
    # amount of projected text. Charged once per row in range(sheet.nrows),
    # empty gap rows included.
    xls_max_rows: int = 220_000
    # Same value as xlsx_max_cells. Charged with sheet.row_len(r): the ragged
    # width xlrd ACTUALLY materialized, not the count of non-empty cells, so
    # one cell at column 255 costs 256.
    xls_max_cells: int = 8_000_000
    # Same value as xlsx_max_output_bytes; charged per rendered line, before
    # it is appended. Fails closed, never truncates.
    xls_max_output_bytes: int = 83_886_080  # 80 MiB
    # New, no XLSX counterpart. Checked against book.nsheets BEFORE the first
    # sheet loads. Explore measured 1000 sheets at ~7 MB and 20000 empty sheets
    # fitting in a 6.6 MB file, so without a cap a file's cost is its sheet
    # count, not its size. Re-measured in apply (2026-10-28, tracemalloc,
    # on_demand + unload_sheet after each sheet): the 20000-empty-sheet file
    # is 6,606,336 B; open_workbook takes 0.37 s at a 3.3 MiB peak, and
    # loading + unloading every sheet takes 7.8 s at a 3.5 MiB peak. With one
    # sheet resident at a time the many-sheets cost is CPU time, not memory:
    # at 1024 sheets the same loop takes 0.17 s. Declared peak-memory ceiling
    # for XLSParser.parse(): 256 MiB (tests/unit/test_xls_memory_ceiling.py).
    # Worst measured shape (2026-10-28): the col255 padding attack at 156.7 MiB
    # -- one whole 65536 x 256 ragged sheet resident when xls_max_cells fires.
    xls_max_sheets: int = 1_024

    # --- CSV ingestion memory bound (ingest-csv-source-type, design.md D1-D9) --- #
    # Five INDEPENDENT caps, every one NOT MEASURED — chosen conservatively
    # (design.md's own honesty declaration: no instrument ran for this
    # change). Each derivation and its revisit condition is carried verbatim
    # from design.md's cap table — do not re-derive or round these numbers.
    # The declared 300 MiB ceiling — CORRECTED post-apply (review-risk
    # CRITICALs RISK-001/RISK-002, corroborated by execution) to a
    # two-branch max() of 166.0 MiB (wide-row branch) and 253.1 MiB
    # (output-accumulation branch, 15.6% margin) — stays an ANALYTICAL
    # bound, not a verified one (no test_csv_memory_ceiling.py is written
    # — speed cut, declared in design.md, accepted as the largest residual
    # risk of this change). See design.md's Declared ceiling section for
    # the full corrected derivation; the original 259.0 MiB / 13.7% margin
    # single-table figure is superseded (it assumed charge_output charged
    # UTF-8 bytes, not worst-case retained bytes — see csv_max_output_bytes
    # below).
    #
    # NOT MEASURED — conservative. Matches json_max_input_bytes: CSV, like
    # JSON, decodes whole before iteration. Worst decode amplification 4x
    # (one astral char forces UCS-4) -> <= 24 MiB resident. Enforced TWICE:
    # router pre-enqueue via _FORMAT_MAX_BYTES (RESIL-001 precedent) and
    # len(raw) in CSVParser.parse() itself, outside try/except.
    # Revisit when: a legitimate business CSV is rejected.
    csv_max_upload_bytes: int = 6_291_456  # 6 MiB
    # NOT MEASURED — conservative. Excel's own hard column limit, charged
    # PER ROW (csv_bounds.RowProjectionBudget.charge_width) — a CSV from the
    # dominant producing tool cannot legitimately exceed it.
    # Revisit when: a non-Excel producer legitimately exceeds it.
    csv_max_columns: int = 16_384
    # NOT MEASURED — conservative. Excel's own hard row limit. Reachable
    # inside the input cap (~6 B/row), so a real guard, not decoration.
    # Revisit when: same condition as csv_max_columns above.
    csv_max_rows: int = 1_048_576
    # NOT MEASURED — conservative. CPython's csv.field_size_limit default,
    # set EXPLICITLY at module import (design.md D7) rather than inherited —
    # 4x XLSX's 32,767-char format ceiling, so no spreadsheet export can
    # legitimately exceed it. Counts CHARACTERS, not bytes (D7) — this is
    # why the setting is named csv_max_field_CHARS, not the proposal's
    # csv_max_field_bytes wording; CPython's csv.field_size_limit counts
    # characters (worst case 131,072 chars = 512 KiB of UTF-8). This is the
    # ONLY pre-allocation guard available: an unterminated opening quote
    # makes csv.reader buffer the rest of the file as one field, and a
    # budget charge can only run after the field already exists.
    # Revisit when: a legitimate long-text field is rejected.
    csv_max_field_chars: int = 131_072
    # CORRECTED post-apply (review-risk CRITICAL 1, RISK-001, corroborated
    # by execution) — REPLACES the original 37,748,736 (36 MiB) derivation
    # below, which assumed charge_output charged UTF-8 ENCODED bytes. It
    # charges WORST-CASE RETAINED bytes instead (len(fragment) * 4,
    # csv_bounds.py's own corrected comment) because a single astral
    # character anywhere in a repeated C1 header forces CPython's PEP 393
    # representation to UCS-4 (4 B/char) for the ENTIRE string, measured at
    # a 4.00x gap over UTF-8 encoding (1,000,001-char string, 1 astral char:
    # 4,000,064 B retained vs 1,000,004 B encoded). Charging 4x always
    # (rather than inspecting each fragment's actual PEP 393 kind) is the
    # safe choice: an "actual kind" per-fragment charge would UNDER-count
    # whenever a LATER, wider fragment on the SAME line retroactively
    # forces the whole joined line — and every earlier fragment already
    # charged as narrow — to the wider kind (str.join promotes the entire
    # result to the widest kind of ANY of its parts).
    #
    # Re-derived via a TWO-BRANCH max() (mirroring xlsx_max_output_bytes'
    # own branch-based ceiling), because RISK-002/WARNING's finding (below,
    # ooxml_max_members's sibling csv_max_columns comment) proved that
    # maximizing "W" (one pathological wide logical row, ~136.0 MiB —
    # ~2,097,152 distinct 1-char UCS-2 fields, 60 B PEP-393 base + 8 B list
    # slot each, chosen to defeat CPython's Latin-1 single-char interning
    # cache) CONSUMES virtually the entire 6 MiB csv_max_upload_bytes
    # budget on ONE row — leaving no raw bytes for any other row to
    # contribute to output accumulation. The two worst cases are therefore
    # mutually exclusive, not additive:
    #   Branch A (wide-row-dominated): R(6.0) + S(24.0) + W_max(136.0)
    #     = 166.0 MiB — independent of this cap; never binding.
    #   Branch B (output-accumulation-dominated, W stays small — one
    #     legitimate max-width row, csv_max_columns=16,384 fields of the
    #     SAME worst-case shape, ~1.1 MiB): R(6.0) + S(24.0) + W(1.1) +
    #     L_ovh(68.0, corrected 60 B UCS-4 base + 8 B list slot per line x
    #     csv_max_rows — was 57.0 MiB under a wrong 49 B ASCII-only
    #     assumption, csv_bounds.py/design.md's own L_ovh correction) +
    #     L_cnt(<= cap, no longer "2 x cap" — the 4x charge already IS the
    #     worst-case retained-byte estimate, so L_cnt <= cap directly) +
    #     J(<= cap + ~8.0 MiB for the uncharged "." and newline chars at
    #     worst-case 4 B/char) + F(2.0, unchanged — already assumed 4
    #     B/char) = 109.1 + 2 x cap.
    # Solving Branch B <= 300 MiB: cap <= 95.45 MiB (zero margin). Choosing
    # a similar ~14-16% margin to the original derivation's 13.7%: cap =
    # 72 MiB (75,497,472 B) gives Branch B = 253.1 MiB, 15.6% margin, well
    # under Branch A's 166.0 MiB too.
    #
    # ACCEPTED CONSEQUENCE, stated plainly: the original ~25.7 MiB
    # "legitimate header-heavy shape" lower-bound below assumed 1
    # byte/char (pure ASCII, UTF-8-charged). Under the 4x-always charge,
    # that SAME shape now charges ~4x higher (~102.8 MiB) even though its
    # TRUE retained memory is still only ~25.7 MiB — it would now be
    # REJECTED by this smaller cap. This is a genuine, disclosed tightening
    # of legitimate capacity traded for closing a real memory-safety gap,
    # per the reviewing lens's own explicit instruction ("csv_max_output_
    # bytes must come down until it fits"). A revised legitimate lower
    # bound at the new cap: ~70 columns x 25-char ASCII-only labels x
    # ~4,000 rows charges close to 72 MiB (~18 MiB of TRUE UTF-8/char
    # content x4), with headroom similar in spirit to the original 1.47x.
    # Revisit when: a legitimate header-heavy file within this new,
    # smaller shape is rejected, or a real measurement pass runs (which
    # could justify a per-fragment "actual kind" charge instead of the
    # always-4x conservative one, recovering headroom for ASCII-only data).
    #
    # ORIGINAL (now-corrected) derivation, kept for the historical record:
    # "Exactly 6x the input cap. Lower bound: the worst modelled LEGITIMATE
    # header-heavy shape (100 columns x 30-char labels, ~5,700 rows)
    # projects to ~25.7 MiB -> 1.47x headroom. Upper bound: the cap enters
    # the 300 MiB ceiling arithmetic FOUR times (L_cnt 2x + J 2x), and the
    # non-output terms total 113 MiB, so 4 x cap <= 187 MiB -> cap <= 47
    # MiB. 36 MiB sits between them with a 13.7% ceiling margin." This
    # assumed charge_output charged UTF-8 bytes (WRONG — see above).
    csv_max_output_bytes: int = 75_497_472  # 72 MiB (corrected, was 36 MiB)

    # --- PPTX ingestion bound (ingesta-pptx) ---------------------------------- #
    # Three layers, mirroring XLSX's shape (infrastructure/parsers/pptx_bounds.py):
    #   1. Container: archive_bounds with the SHARED ooxml_max_decompressed_bytes
    #      above, unchanged, but PPTX's OWN member cap (pptx_max_members below:
    #      a real deck has ~4 members per slide, so the shared 1024 would reject
    #      a legitimate deck long before pptx_max_slides). No PPTX-specific byte
    #      cap: a deck's bulk is media (JPEG/PNG/MP4, already compressed, so
    #      decompressed ~= compressed <= upload_max_bytes); that bound's job is
    #      XML bombs.
    #   2. Per XML part: a governed read capped in bytes, parsed elements and
    #      attributes — each part is parsed into a DOM (one at a time, freed
    #      before the next), so those counts are what bound that DOM's size,
    #      not the bytes — AND in the SHAPE of its names (RISK-001): tag size,
    #      name/URI length and distinct names, because the parser keeps every
    #      distinct expanded name {uri}local alive for the whole part and expat
    #      copies the URI into every name it expands.
    #   3. Projection: slides (sldIdLst ENTRIES, not distinct parts), shapes
    #      visited (inside groups too, cumulative), group depth, output bytes.
    # Every cap fails closed with a ParseError naming its own setting — never a
    # silent truncation. NOT MEASURED against a real-deck corpus: the values
    # below are conservative headroom over realistic decks (a slide part is
    # typically 10-100 KB and a few thousand elements); the peak at these
    # maxima is pinned by tests/unit/test_pptx_memory_ceiling.py. The NAME-SHAPE
    # caps below ARE measured: four real decks (2026-10-27, 80-260 members)
    # peaked at a 73-char namespace URI, a 93-char expanded name, 121 distinct
    # names, a 1,010-byte start tag and 6,171 attributes in one part.
    #
    # Counts sldIdLst entries: one part listed N times would otherwise be
    # re-parsed N times.
    pptx_max_slides: int = 1_000
    # Zip members of a deck, passed to archive_bounds INSTEAD of the shared
    # ooxml_max_members (which stays 1024 for DOCX/XLSX). A slide costs 2
    # members (part + rels), 4 with notes (the notes part has its own rels),
    # plus layouts, masters and media: a pptx_max_slides deck with notes is
    # ~4000+; 8192 is ~2x that.
    # Same job as the shared cap — each member still allocates a decompressor
    # in archive_bounds — so it stays a cap, just a deck-sized one.
    pptx_max_members: int = 8_192
    # Per XML part (slide, notes, presentation, rels), decompressed bytes.
    pptx_max_part_bytes: int = 16_777_216  # 16 MiB
    # Per XML part, parsed elements — bounds the DOM held for one part.
    pptx_max_part_elements: int = 250_000
    # Per XML part, attributes (namespace declarations included). Without it
    # the attribute dicts grow with the part's BYTES, not its elements: a
    # 16 MiB part of short repeated attributes measured 139 MiB, and the
    # shortest legal shape extrapolates past 200 MiB. 1,000,000 = 4 per element
    # at pptx_max_part_elements, the shape test_pptx_memory_ceiling.py pins.
    pptx_max_part_attributes: int = 1_000_000
    # Per XML part, bytes of ONE markup tag (start/end tag or declaration),
    # checked on the bytes BEFORE the parser sees them: expat builds every
    # attribute of a start tag before any Python callback can run, so one
    # 16 MiB tag of distinct attributes measured 26x its size. Real max: ~1 KB.
    pptx_max_tag_bytes: int = 65_536  # 64 KiB
    # Characters of a namespace URI (checked when DECLARED, before any name
    # uses it) and of an expanded name {uri}local. Every distinct name holds a
    # copy of its URI and every element/attribute copies it again, so the URI
    # length multiplies both memory and CPU. Real max: 73 (URI), 93 (name).
    pptx_max_xml_name_chars: int = 256
    # Per XML part, distinct names held for the whole parse: expanded element
    # and attribute names, namespace prefixes and namespace URIs. Real max: 121.
    pptx_max_part_distinct_names: int = 4_096
    # Cumulative XML bytes parsed across the whole deck, re-reads included.
    # Equal to ooxml_max_decompressed_bytes ON PURPOSE: a deck that parses
    # every part once can never reach it (layer 1 already capped the total),
    # so it only binds re-read amplification (duplicate sldIdLst entries).
    pptx_max_xml_bytes: int = 104_857_600  # 100 MiB
    # Shapes visited (p:sp, p:grpSp, p:graphicFrame, p:pic, p:cxnSp, ...),
    # cumulative across slides and notes, including those inside groups.
    pptx_max_shapes: int = 100_000
    # p:grpSp / mc:AlternateContent nesting. Real decks rarely exceed 3-4.
    pptx_max_group_depth: int = 32
    # UTF-8 bytes of the projected text. A 500-slide text-heavy deck projects
    # to a few MiB.
    pptx_max_output_bytes: int = 16_777_216  # 16 MiB

    # --- Aggregate query guard kill switch (tabular-aggregation-guard, design D6) --- #
    # Resolved at the composition root: build_graph chooses the conditional-edge
    # MAPPING (enabled -> aggregate_guard node; disabled -> straight to generator),
    # keeping route_after_rerank/route_after_guard pure (no Settings read inside a
    # route function). Default True (the guard is the fix this change ships).
    # W1 (post-apply-review correction): disabling requires an env-var change PLUS
    # a pod restart — NOT "no redeploy". get_settings() is @lru_cache(maxsize=1)
    # (this module, below), so an already-running pod never observes an env change
    # without restarting; and AGGREGATE_GUARD_ENABLED is now plumbed into the Helm
    # ConfigMap (charts/mobeats-kb/templates/configmaps.yaml) so it is settable at
    # all. What IS true and unchanged: no CODE change and no image rebuild — the
    # graph logic itself never changes, and the frontend needs no action either way
    # (`confidence` never stops being emitted regardless of this flag).
    aggregate_guard_enabled: bool = True

    # Kill switch of the client extraction (inventario-documentos-por-cliente, D11). Off: the
    # ingest hook enqueues nothing and an already-queued ``extract_source_clients`` job is a
    # no-op. Read by the WORKER (env var + pod restart), like the flag above.
    client_extraction_enabled: bool = True

    # Wall-clock bound of ONE extraction LLM call (inventario-documentos-por-cliente, RES-003).
    # Past it the call is cancelled and handled as ``LLMUnavailableError`` (retryable), so a hung
    # Bedrock call cannot hold the single worker slot until arq's ``job_timeout``. Read by the
    # WORKER (env var + pod restart).
    client_extraction_llm_timeout_s: float = Field(default=60.0, gt=0)

    # Kill switch of the ``inventory`` intent (inventario-documentos-por-cliente, D3). Served to
    # the handlers through ``QueryTuning.inventory_enabled`` like the tunables below, NOT read
    # by any node. Off (INVENTORY_INTENT_ENABLED=false + pod restart): a question the analyzer
    # classifies ``inventory`` is answered by the generator, as before the intent existed.
    inventory_intent_enabled: bool = True

    # Rate limit of ``GET /sources/{id}/download`` (inventario-documentos-por-cliente, D21): fixed
    # windows in Valkey per (org, user). 30/min and 300/h are a PROPOSAL, not a measurement (see
    # docs/planning/pendientes.md); the ConfigMap can retune them with a pod restart. ``ge=1``: a 0
    # would refuse every download of every user, so it stops the boot instead of the users.
    source_download_limit_per_minute: int = Field(default=30, ge=1)
    source_download_limit_per_hour: int = Field(default=300, ge=1)

    # --- Tunables of a query turn (streaming-e-hilo-de-conversacion, design D7) --- #
    # Served to the handlers ONLY through ``QueryTuningPort`` (``get_query_tuning``):
    # ``EnvQueryTuningProvider`` copies these five once and every request resolves
    # them through the port, never by reading Settings. Bounds have ONE owner,
    # ``QueryTuning`` (ports/query_tuning_port.py), and ``_validate_query_tuning``
    # below runs that same rule at boot, so a bad env var stops the pod instead of
    # failing every turn. Same operational model as ``aggregate_guard_enabled``:
    # env var (Helm ConfigMap) + pod restart.
    #   HISTORY_TURNS            0..10, 0 disables the thread AND the rewrite
    #   HISTORY_ANSWER_MAX_CHARS 200..8000, per-answer truncation of the thread
    #   STREAMING_ENABLED        false -> POST /query/stream answers 503 and the
    #                            client falls back to POST /query (rollback level 1)
    #   HEARTBEAT_INTERVAL_S     5..20, SSE ": ping" after this much silence (ALB idle 60 s)
    #   TURN_MAX_DURATION_S      30..120, hard ceiling of a turn on BOTH transports
    #                            (/query and /query/stream; past it: failed turn, 503)
    history_turns: int = 3
    history_answer_max_chars: int = 2000
    streaming_enabled: bool = True
    heartbeat_interval_s: float = 15.0
    turn_max_duration_s: float = 120.0

    # --- Invitation e-mail (usuarios-invitacion-y-borrado, design D7) -------- #
    # Ships INERT: the flag is off, so the composition root
    # (``get_invitation_mailer``) builds the disabled mailer and no path sends.
    # Turning it on is an operator step (runbook docs/setup/invitaciones-ses-runbook.md)
    # and ``_require_coherent_invitation_email`` below refuses to boot a half-configured
    # sender. No secret here: SES is reached through the pod's IRSA role.
    #   INVITATION_EMAIL_ENABLED  false -> NullInvitationMailer (enabled=False)
    #   INVITATION_SENDER         From address, an SES-verified identity
    #   INVITATION_SENDER_NAME    display name of the From header
    #   SES_REGION                region of the SES identity
    #   SES_CONFIGURATION_SET     optional; empty -> ConfigurationSetName omitted
    invitation_email_enabled: bool = False
    invitation_sender: str = ""
    invitation_sender_name: str = ""
    ses_region: str = ""
    ses_configuration_set: str = ""

    @model_validator(mode="after")
    def _validate_query_tuning(self) -> Settings:
        """Refuse an out-of-range tunable at boot, with ``QueryTuning``'s own rule."""
        QueryTuning(
            history_turns=self.history_turns,
            history_answer_max_chars=self.history_answer_max_chars,
            streaming_enabled=self.streaming_enabled,
            heartbeat_interval_s=self.heartbeat_interval_s,
            turn_max_duration_s=self.turn_max_duration_s,
            inventory_enabled=self.inventory_intent_enabled,
        )
        return self

    @field_validator("identity_database_url")
    @classmethod
    def _require_identity_database_url(cls, v: str) -> str:
        """Reject an empty/blank ``IDENTITY_DATABASE_URL`` (design §8 R3).

        The OPPOSITE of ``_coerce_empty_endpoint_to_none`` right below, and the
        opposite of ``reconciler_database_url``'s empty default, on purpose:
        ``mobeats_identity`` resolves ``email -> (user_id, org_id, status)``
        before any org GUC exists, on EVERY protected request. An unset value
        used to fall back to a DSN with the dev password compiled into this file,
        so a mis-wired environment looked configured and failed later, per
        request, as an indistinguishable 401.

        Whitespace counts as empty: a stray space in a K8s Secret would otherwise
        pass this gate and fail at connection time instead.
        """
        if not v.strip():
            raise ValueError(
                "IDENTITY_DATABASE_URL must be set to a non-empty DSN for the "
                "`mobeats_identity` role. Unlike RECONCILER_DATABASE_URL there is no "
                "inert mode: every protected request resolves identity through it. "
                "See design.md §8 R3 and charts/mobeats-kb/templates/secrets.yaml."
            )
        return v

    @field_validator("storage_endpoint_url", mode="before")
    @classmethod
    def _coerce_empty_endpoint_to_none(cls, v: Any) -> Any:
        """Coerce STORAGE_ENDPOINT_URL='' to None.

        boto3.client('s3', endpoint_url='') raises ValueError: Invalid endpoint.
        An empty string means 'not set' — treat the same as None (→ AWS S3 real).
        """
        if v == "":
            return None
        return v

    @model_validator(mode="after")
    def _require_google_workspace_hd_when_google_is_the_issuer(self) -> Settings:
        """Refuse to boot with a Google issuer and no Workspace domain configured.

        (identity-authz-and-areas §5, orchestrator correction 2026-08-24 —
        same fail-closed-at-boot shape as ``_require_identity_database_url``
        above, applied to a DIFFERENT gap: this one is a cross-field check —
        "is the issuer Google" AND "is the domain unset" — which a single-field
        ``field_validator`` cannot express, hence ``model_validator(mode="after")``
        instead.)

        ``OIDCAuthAdapter._require_workspace_domain`` SKIPS its own ``hd``
        check entirely when the FILTERED ``google_workspace_hds`` tuple is
        empty (correct for Keycloak/Cognito, which never emit ``hd`` at all —
        see that method's own docstring). The condition below is therefore
        ``not self.google_workspace_hds`` and NOT
        ``not self.google_workspace_hd``: the raw string ``" , , "`` is truthy
        while the filtered tuple is empty, so gating on the raw string would
        reinstate the exact fail-open this validator exists to close — and it
        type-checks clean, so no gate would catch the substitution.
        That skip is safe ONLY because THIS validator makes
        the dangerous combination — a real Google deployment with no domain
        configured — impossible to start in the first place. Without this
        gate, an operator who points ``OIDC_ISSUER`` at Google but forgets
        ``GOOGLE_WORKSPACE_HD`` would get a running process that accepts ANY
        Google account, Workspace or not — a fail-open that would not surface
        as an error anywhere until an unauthorized personal account actually
        logged in.

        Deliberately narrow match on ``"accounts.google.com"`` (present in
        BOTH accepted issuer forms, ``accounts.google.com`` and
        ``https://accounts.google.com`` — R5) rather than an allowlist of
        "non-Google" issuers: this repo's Keycloak/local default
        (``http://mobeats-kb-keycloak:...``) and any future non-Google IdP
        simply never match, so they are unaffected without needing to be
        named here.
        """
        if "accounts.google.com" in self.oidc_issuer and not self.google_workspace_hds:
            raise ValueError(
                "GOOGLE_WORKSPACE_HD must name at least ONE Workspace domain when "
                "OIDC_ISSUER is Google (contains 'accounts.google.com'). It is a "
                "COMMA-SEPARATED list, read through the filtered "
                "Settings.google_workspace_hds tuple (split on commas, each entry "
                "stripped, blanks dropped) — so a value holding only commas and/or "
                "whitespace counts as UNSET here even though it is a non-empty "
                "string. Without at least one domain, OIDCAuthAdapter would accept "
                "ANY Google account, Workspace or personal — the hd check it enforces "
                "is skipped precisely when that FILTERED tuple is empty. "
                "See design.md §5 and infrastructure/adapters/auth/oidc_adapter.py "
                "(_require_workspace_domain)."
            )
        return self

    @model_validator(mode="after")
    def _require_coherent_self_service_provisioning(self) -> Settings:
        """Refuse self-service auto-provisioning without its four preconditions (D1).

        ``self_service_org_id`` non-empty is the feature gate — empty reproduces
        today's ``CODE_UNKNOWN_USER`` rejection exactly
        (``PostgresIdentityAdapter.resolve``), so this validator returns
        immediately when it is empty. Once it is set, ALL FOUR of the following
        must hold, or the process refuses to boot rather than accepting logins
        under a broken security premise — each one guards a DIFFERENT failure
        mode, same fail-closed-at-boot shape as
        ``_require_google_workspace_hd_when_google_is_the_issuer`` right above:

        - it parses as a UUID: ``users.org_id`` is a FK to ``orgs(id)``, so a
          malformed value would fail the provisioning INSERT at the FIRST
          self-service login, not at boot.
        - the FILTERED ``google_workspace_hds`` tuple is non-empty: the entire
          security premise of self-service is the ``hd`` check, which
          ``OIDCAuthAdapter._require_workspace_domain`` SKIPS entirely when
          that tuple is empty — self-service with the check skipped would
          provision ANY Google account, Workspace or personal. Read from the
          tuple, never from the raw ``google_workspace_hd`` string: ``" , , "``
          is truthy as a string and empty as a domain set.
        - ``oidc_issuer`` names Google (``"accounts.google.com" in oidc_issuer``):
          Keycloak/Cognito never emit ``hd`` at all, so self-service can never be
          safe there. Declared limitation: no self-service in local dev.
        - ``session_auth_enabled`` is true. Non-obvious: in IdP mode
          ``middleware/auth.py`` calls ``resolve()`` on EVERY request, so an
          unguarded feature gate would make provisioning a WRITE on the
          per-request path — exactly the property ``resolve_by_user_id``'s
          read-only contract removed on purpose. This clause is what makes
          "``resolve()`` has one call site" configuration-enforced instead of
          code-reading-enforced.
        """
        org_id = self.self_service_org_id.strip()
        if not org_id:
            return self

        try:
            uuid.UUID(org_id)
        except ValueError as exc:
            raise ValueError(
                f"SELF_SERVICE_ORG_ID={org_id!r} is not a valid UUID. users.org_id is "
                "a foreign key to orgs(id); a malformed value would fail the "
                "provisioning INSERT at the FIRST self-service login, not at boot."
            ) from exc

        # Not a live fail-open. The mechanism below was RE-DERIVED from the code
        # during review (multi-domain-workspace-access): the first version of
        # this comment described a control flow that does not exist, and this
        # comment exists precisely so a future reader can re-verify WITHOUT
        # re-deriving, so the wrong mechanism was worse than no mechanism.
        #
        # What actually holds: pydantic runs `model_validator`s in declaration
        # order, so `_require_google_workspace_hd_when_google_is_the_issuer`
        # above always runs first, and it raises exactly when the issuer IS
        # Google AND the filtered domain set is empty. Reaching this line
        # therefore means NOT(Google AND empty) — the issuer isn't Google, OR
        # the set is already non-empty.
        #
        # So this clause can never fire on the Google path. On a NON-Google
        # issuer it CAN, and it does: measured 2026-09-02, a valid
        # SELF_SERVICE_ORG_ID + `GOOGLE_WORKSPACE_HD=" , , "` + the Keycloak
        # issuer raises HERE (`IDENTITY_DATABASE_URL` must also be set, or
        # `_require_identity_database_url` fires earlier and hides it). There
        # is no `return` between this line and the issuer clause below: that
        # clause sits AFTER this one and RAISES rather than returns, so it
        # cannot pre-empt this one. The safety conclusion is unchanged — both
        # clauses refuse to boot, and self-service on a non-Google issuer is
        # refused either way — only the diagnostic order differs: the operator
        # is told about GOOGLE_WORKSPACE_HD before being told about
        # OIDC_ISSUER, which is the less specific of the two causes.
        #
        # Testing the FILTERED tuple here instead of the raw string is what
        # keeps this guard correct on its own terms if a future edit reorders
        # the validators or drops the issuer condition above — see
        # `google_workspace_hds`'s docstring for why raw-string truthiness is
        # the wrong check.
        if not self.google_workspace_hds:
            raise ValueError(
                "SELF_SERVICE_ORG_ID requires GOOGLE_WORKSPACE_HD to be set: the "
                "entire security premise of self-service provisioning is the `hd` "
                "check, which OIDCAuthAdapter skips when this value is empty — "
                "self-service with the check skipped would provision ANY Google "
                "account, Workspace or personal."
            )

        if "accounts.google.com" not in self.oidc_issuer:
            raise ValueError(
                "SELF_SERVICE_ORG_ID requires OIDC_ISSUER to be Google (contains "
                "'accounts.google.com'): Keycloak/Cognito never emit `hd` at all, "
                "so self-service can never be safe there."
            )

        if not self.session_auth_enabled:
            raise ValueError(
                "SELF_SERVICE_ORG_ID requires the session-token signer to be "
                "fully configured (SESSION_TOKEN_* / session_auth_enabled): in "
                "IdP mode middleware/auth.py calls resolve() on EVERY request, "
                "so an unguarded feature gate would make provisioning a WRITE "
                "on the per-request path."
            )

        return self

    @model_validator(mode="after")
    def _require_coherent_invitation_email(self) -> Settings:
        """Refuse to boot with the invitation flag on and a sender that cannot work (D7).

        Off is the shipped default and returns immediately. On, each clause guards a
        DIFFERENT failure that would otherwise surface only when an Admin creates a
        user — as an invitation that never arrives, with no configuration error
        anywhere:

        - ``INVITATION_SENDER`` without ``@`` is not an address SES can send from.
        - an empty ``SES_REGION`` leaves the ``sesv2`` client without an endpoint.
        - a ``FRONTEND_ORIGIN`` that is not ``https://`` would put the default
          ``http://localhost:3000`` link in a real person's inbox.
        """
        if not self.invitation_email_enabled:
            return self

        if "@" not in self.invitation_sender:
            raise ValueError(
                "INVITATION_SENDER must be an e-mail address (contain '@') when "
                "INVITATION_EMAIL_ENABLED is true: it is the From address of every "
                "invitation and must be an SES-verified identity."
            )

        if not self.ses_region.strip():
            raise ValueError(
                "SES_REGION must be set when INVITATION_EMAIL_ENABLED is true: the "
                "sesv2 client has no endpoint without it."
            )

        if not self.frontend_origin.startswith("https://"):
            raise ValueError(
                "FRONTEND_ORIGIN must start with https:// when INVITATION_EMAIL_ENABLED "
                "is true: the invitation links to it, and the default would send a "
                "localhost link to a real inbox."
            )

        return self

    @field_validator("session_token_kid_previous")
    @classmethod
    def _strip_previous_kid(cls, v: str) -> str:
        """Normalise the previous KID at the boundary (RISK-004).

        Not cosmetic tidying — it removes a SECOND READER of the same question.
        ``_require_coherent_previous_key_config`` decides "is a previous key
        configured?" on the STRIPPED pair and returns early when both are empty;
        ``get_session_token_issuer`` decided the same question on the RAW value. A
        whitespace-only ``SESSION_TOKEN_KID_PREVIOUS`` with an empty previous PEM
        therefore satisfied BOTH the "both or neither" refusal (nothing
        configured, legal) AND the composition root's truthiness test (something
        configured), which installed a ``"   "`` kid pointing at EMPTY key
        material in the trusted verification map.

        That map is the verifier's entire authority: an entry whose material
        cannot verify anything means the declared rotation overlap does not exist
        — exactly the failure that validator's own rationale says it is there to
        prevent.

        Stripping here rather than in the caller is deliberate: every future
        reader agrees automatically instead of having to remember to strip.

        SCOPED TO THE KID, and the PEM is deliberately left alone. Verified rather
        than assumed symmetric: with a real kid and a blank PEM the validator's own
        ``.strip()`` leaves the kid set, so the pair reads as half-configured and
        is already REFUSED — only the both-blank case reached the second reader.
        And the composition root reads the previous PEM only when the kid is
        non-empty, which is precisely when the validator has already proven that
        PEM parses. Re-encoding key material to fix a bug that lives in a label
        would be a wider change on the signing path for no gain.
        """
        return v.strip()

    @field_validator("session_token_ttl_seconds")
    @classmethod
    def _bound_session_token_ttl(cls, v: int) -> int:
        """Reject a non-positive or implausibly large session TTL at boot."""
        if v <= 0:
            raise ValueError(
                f"SESSION_TOKEN_TTL_SECONDS must be positive, got {v}. A zero or "
                "negative TTL issues tokens that are already expired when minted."
            )
        if v > _SESSION_TOKEN_TTL_MAX_SECONDS:
            raise ValueError(
                f"SESSION_TOKEN_TTL_SECONDS={v} exceeds the "
                f"{_SESSION_TOKEN_TTL_MAX_SECONDS}s (24 h) bound. If this was "
                "meant to be milliseconds, use seconds. If a longer session is "
                "genuinely wanted, raise the bound deliberately — do not widen it "
                "to make a typo boot."
            )
        return v

    @model_validator(mode="after")
    def _require_coherent_session_token_config(self) -> Settings:
        """Refuse to boot on a HALF-configured session signer.

        Same fail-closed-at-boot shape as
        ``_require_google_workspace_hd_when_google_is_the_issuer`` above, applied to
        a different gap. Nothing configured is legal, and the LIVE reason is
        pre-flip IdP mode: while `session_auth_enabled` is false the middleware
        validates the IdP's own token and this signer is never consulted, so an
        empty set of `SESSION_TOKEN_*` is a real deployment state, not a
        half-finished one. (The older justification — "B1 ships the adapter
        unwired" — has been RETRACTED: `session_token_adapter.py:15-18` records
        that the adapter IS wired now. A MUST whose stated reason expired invites
        the next reader to delete the MUST.) What is not legal is a subset: a
        private key
        with no public key, keys with no issuer/audience/kid, or a value that is
        not PEM-shaped at all. Every one of those constructs happily and then fails
        on the FIRST login attempt, where the operator sees a broken login and no
        configuration error anywhere.

        The core group is FIVE fields now, not four (self-service-tekiio-
        provisioning, design D4 #2): ``kid`` joined it because a kid-keyed verifier
        cannot resolve a key it has no label for — a signer configured without a
        kid fails exactly like one configured without an issuer, just one request
        later (the first one that hits ``verify_token``, not the first login).

        The PEM check HERE is deliberately a SHAPE check, not a parse, and the
        reason is NOT a dependency boundary. That claim used to sit in this
        docstring; the same class refutes it 130 lines below
        (``_require_corresponding_key_pair``: import-linter's contracts constrain
        ``domain``/``application``/``ports``/``rag``, NOT ``api``), and two of this
        class's own validators import ``cryptography`` anyway. Leaving both
        accounts standing meant one class carried two contradictory explanations
        of a single constraint.

        The real reason is division of labour: this validator answers "is every
        piece PRESENT", which a shape check answers completely for the realistic
        error (a blank, truncated, or wrong env var). Whether the material PARSES
        and whether the two halves CORRESPOND are separate questions, and they are
        genuinely checked — by ``_require_corresponding_key_pair`` and by the
        previous-key validator, both of which do parse.
        """
        parts = {
            "SESSION_TOKEN_PRIVATE_KEY_PEM": (
                self.session_token_private_key_pem.get_secret_value().strip()
            ),
            "SESSION_TOKEN_PUBLIC_KEY_PEM": self.session_token_public_key_pem.strip(),
            "SESSION_TOKEN_ISSUER": self.session_token_issuer.strip(),
            "SESSION_TOKEN_AUDIENCE": self.session_token_audience.strip(),
            "SESSION_TOKEN_KID": self.session_token_kid.strip(),
        }
        provided = {name for name, value in parts.items() if value}
        if not provided:
            return self

        missing = sorted(name for name, value in parts.items() if not value)
        if missing:
            raise ValueError(
                "Session token configuration is incomplete: "
                f"{', '.join(missing)} is empty while {', '.join(sorted(provided))} "
                "is set. A partial configuration boots and then fails on the first "
                "login. Set all five or none."
            )

        for name in ("SESSION_TOKEN_PRIVATE_KEY_PEM", "SESSION_TOKEN_PUBLIC_KEY_PEM"):
            if "-----BEGIN" not in parts[name]:
                raise ValueError(
                    f"{name} does not look like a PEM block (no '-----BEGIN'). "
                    "A truncated or wrong env var would otherwise surface only when "
                    "the first token is signed."
                )

        self._require_the_current_pair_to_correspond(
            private_pem=parts["SESSION_TOKEN_PRIVATE_KEY_PEM"],
            public_pem=parts["SESSION_TOKEN_PUBLIC_KEY_PEM"],
        )

        self._require_coherent_previous_key(
            current_kid=parts["SESSION_TOKEN_KID"],
            current_public_pem=parts["SESSION_TOKEN_PUBLIC_KEY_PEM"],
        )

        return self

    def _require_coherent_previous_key(self, *, current_kid: str, current_public_pem: str) -> None:
        """Refuse to boot on a half-configured or unsafe PREVIOUS verification key.

        The previous key (design D4 #5-#9, D7 rotation overlap) is an OPTIONAL but
        COHERENT pair: ``session_token_public_key_pem_previous`` +
        ``session_token_kid_previous``. Empty is legal — most of this token's life
        has no rotation in flight. Configuring one half without the other is not:
        a public key with no kid is unreachable (verification resolves by kid,
        never by trying every configured key — design D6), and a kid with no key
        would reject every token signed with it. Both read as harmless and are
        not — the same "inert config that looks like protection" class design D4
        names for the mirror-image core-group case.

        Deliberately NOT correspondence-checked against the CURRENT private key
        (see ``_require_the_current_pair_to_correspond``'s docstring): a
        legitimate previous public key was generated alongside a previous PRIVATE
        key that no longer exists, so by design it does not correspond to the
        current one. Checking it anyway would refuse to boot the moment a second
        key is configured — precisely the failure this change exists to close
        (proposal Risk #1).

        Design D4 #7/#9, resolved 2026-09-01 in favour of the design (spec
        requirement ``la-clave-anterior-se-parsea-y-tiene-que-ser-distinta-de-
        la-actual`` — an earlier version of this same spec field said the
        previous key validates by PEM shape only, and no scenario backed #9;
        that sentence was the contradiction, not this check). The previous key
        MUST also **parse** as a public key (#7) — an unparseable previous key
        cannot verify anything, so the declared overlap does not exist, and the
        symptom would be old-key-signed tokens 401ing with nobody having
        rotated. And it MUST NOT be the SAME key as the current one (#9),
        compared DER-normalized (``SubjectPublicKeyInfo``) rather than by PEM
        text, because the same key material admits different PEM encodings
        (headers, line breaks, line length) and a textual comparison would
        approve the exact case this refusal exists to reject. The same key
        configured twice makes rotation a silent no-op: nothing breaks, which
        is exactly the problem the other boot validators exist to catch.
        Neither check compares against the current PRIVATE key — #9 only
        compares the previous PUBLIC key against the current PUBLIC key.
        """
        previous_public = self.session_token_public_key_pem_previous.strip()
        previous_kid = self.session_token_kid_previous.strip()

        previous_parts = {
            "SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS": previous_public,
            "SESSION_TOKEN_KID_PREVIOUS": previous_kid,
        }
        provided_previous = {name for name, value in previous_parts.items() if value}
        if not provided_previous:
            return

        missing_previous = sorted(name for name, value in previous_parts.items() if not value)
        if missing_previous:
            raise ValueError(
                "SESSION_TOKEN previous-key configuration is incomplete: "
                f"{', '.join(missing_previous)} is empty while "
                f"{', '.join(sorted(provided_previous))} is set. The previous "
                "public key and its kid must be configured together, or neither."
            )

        if "-----BEGIN" not in previous_public:
            raise ValueError(
                "SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS does not look like a PEM "
                "block (no '-----BEGIN')."
            )

        from cryptography.hazmat.primitives import serialization

        try:
            previous_public_key = serialization.load_pem_public_key(previous_public.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise ValueError(
                "SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS is PEM-shaped but could not "
                f"be parsed as a public key: {exc}. An unparseable previous key "
                "cannot verify anything, so the declared overlap does not exist — "
                "the symptom would be tokens signed with the old key starting to "
                "401 with nobody having rotated."
            ) from exc

        if previous_kid == current_kid:
            raise ValueError(
                "SESSION_TOKEN_KID_PREVIOUS must differ from SESSION_TOKEN_KID: a "
                "trusted key set with two identical kid entries would leave one "
                "key unreachable without anyone noticing."
            )

        as_der = {
            "encoding": serialization.Encoding.DER,
            "format": serialization.PublicFormat.SubjectPublicKeyInfo,
        }
        current_public_key = serialization.load_pem_public_key(current_public_pem.encode("utf-8"))
        previous_der = previous_public_key.public_bytes(**as_der)  # type: ignore[arg-type]
        current_der = current_public_key.public_bytes(**as_der)  # type: ignore[arg-type]
        if previous_der == current_der:
            raise ValueError(
                "SESSION_TOKEN_PUBLIC_KEY_PEM_PREVIOUS is the SAME key as "
                "SESSION_TOKEN_PUBLIC_KEY_PEM (same DER-normalized "
                "SubjectPublicKeyInfo, regardless of PEM encoding). Configuring "
                "the same key twice makes rotation a silent no-op: you believe "
                "you rotated, later retire the 'previous' key believing the "
                "window closed, and everything still verifies because there "
                "were never two keys."
            )

    @staticmethod
    def _require_the_current_pair_to_correspond(*, private_pem: str, public_pem: str) -> None:
        """Refuse to boot when the two configured CURRENT keys are not a pair.

        Applies ONLY to the current signing pair, never to the previous
        (verification-only) key — see ``_require_coherent_previous_key``'s
        docstring for why that is by design, not an oversight. This method's own
        renaming (from ``_require_the_key_pair_to_correspond``) is what makes that
        scope explicit; the body is otherwise unchanged.

        RESIL-002, CRITICAL from the 4R, and MEASURED rather than reasoned. A probe with a
        deliberately mismatched pair showed: the process BOOTS, ``issue()`` emits a token
        happily, and ``verify_token()`` then rejects that same token with "Signature
        verification failed". Every login succeeds and every subsequent request 401s — a
        total outage presenting with no configuration error anywhere, which is exactly the
        failure class the other boot validators exist to eliminate.

        Plausible rather than theoretical: rotation is manual (declared debt, design D3)
        and the two keys are separate Secrets Manager properties a human has to update
        together.

        The shape check above cannot catch it — both values ARE valid PEM blocks.

        DERIVES the public key from the private one and compares, rather than doing a
        sign/verify round trip: same guarantee, no signature to generate, and the
        comparison is exact.

        The earlier version of this method's docstring claimed a parse would put "a crypto
        dependency in api/, and the hexagonal boundary keeps crypto in infrastructure/".
        That was OVERSTATED: import-linter's contracts constrain ``domain``,
        ``application``, ``ports`` and ``rag`` — not ``api`` — so this import breaks
        nothing. The real reason the check was shape-only was that nobody had costed the
        failure it misses.
        """
        from cryptography.hazmat.primitives import serialization

        try:
            private_key = serialization.load_pem_private_key(
                private_pem.encode("utf-8"), password=None
            )
        except (ValueError, TypeError) as exc:
            raise ValueError(
                "SESSION_TOKEN_PRIVATE_KEY_PEM is PEM-shaped but could not be parsed as a "
                f"private key: {exc}. Signing would fail on the first login."
            ) from exc

        try:
            configured_public = serialization.load_pem_public_key(public_pem.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise ValueError(
                "SESSION_TOKEN_PUBLIC_KEY_PEM is PEM-shaped but could not be parsed as a "
                f"public key: {exc}. Verification would fail on the first request."
            ) from exc

        as_bytes = {
            "encoding": serialization.Encoding.PEM,
            "format": serialization.PublicFormat.SubjectPublicKeyInfo,
        }
        derived = private_key.public_key().public_bytes(**as_bytes)  # type: ignore[arg-type]
        if derived != configured_public.public_bytes(**as_bytes):  # type: ignore[arg-type]
            raise ValueError(
                "SESSION_TOKEN_PRIVATE_KEY_PEM and SESSION_TOKEN_PUBLIC_KEY_PEM are not a "
                "pair: the public key derived from the private one does not match the "
                "configured public key. Measured consequence if this booted: every login "
                "succeeds and every subsequent request returns 401, because the verifier "
                "rejects the tokens the issuer signs — with no configuration error "
                "anywhere. Most likely cause is a half-finished key rotation (the two keys "
                "are separate Secrets Manager properties)."
            )

    @property
    def session_auth_enabled(self) -> bool:
        """Whether the app authenticates with the session token it signs itself.

        The signer being configured IS the switch: there is no separate boolean to get
        out of step with the keys. THREE readers depend on this meaning one thing —
        ``_require_exchange_credentials_when_sessions_are_signed`` below,
        ``get_auth_port`` (which validator the middleware gets) and
        ``get_current_claims`` (how identity is resolved). If they disagreed, the app
        would mint tokens nobody accepts, or resolve identity by a claim the token does
        not carry.

        PUBLIC, not underscored: it is read from two other modules, and a private name
        read from outside the class misstates its scope.
        """
        return bool(
            self.session_token_private_key_pem.get_secret_value().strip()
            and self.session_token_public_key_pem.strip()
            and self.session_token_issuer.strip()
            and self.session_token_audience.strip()
        )

    @model_validator(mode="after")
    def _require_exchange_credentials_when_sessions_are_signed(self) -> Settings:
        """Refuse to boot able to SIGN a session but unable to START one.

        Once the session signer is configured, every login goes through the
        authorization-code exchange, and that exchange needs the client secret — this
        is the measured part, not a precaution: without it the provider answers
        ``400 invalid_request / client_secret is missing``. A process that boots in that
        state presents as "the login is broken" with no configuration error anywhere,
        which is the worst place to discover a missing env var.

        The converse is deliberately LEGAL: exchange credentials may be present before
        the signer is wired. That is the state B1 shipped in, and
        ``test_exchange_credentials_without_session_tokens_are_accepted`` is the
        positive control that keeps this validator from breaking it.
        """
        if not self.session_auth_enabled:
            return self

        if not self.oidc_client_secret.get_secret_value().strip():
            raise ValueError(
                "OIDC_CLIENT_SECRET must be set once the session signer is configured: "
                "every login then goes through the authorization-code exchange, and the "
                "provider rejects that exchange without a client secret (measured: "
                "400 invalid_request / client_secret is missing)."
            )

        if not self.oidc_token_endpoint.strip():
            raise ValueError(
                "OIDC_TOKEN_ENDPOINT must be set once the session signer is configured: "
                "the code exchange posts there, and the endpoint is configuration rather "
                "than a hardcoded provider URL on purpose (design D10)."
            )

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide :class:`Settings` singleton.

    Memoized with ``lru_cache(maxsize=1)`` so the Settings object is constructed
    ONCE per process (reads environment variables at construction time). This is
    the CANONICAL singleton — both ``api/dependencies.py`` and
    ``infrastructure/persistence/postgres/session.py`` import from here to avoid
    duplicating the singleton pattern and the associated cache-clear calls in tests.

    Tests must call ``get_settings.cache_clear()`` before overriding env vars, and
    ``get_settings.cache_clear()`` again in teardown to restore the default.
    """
    return Settings()
