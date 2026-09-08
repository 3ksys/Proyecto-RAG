# Delta: keycloak-realm

> **Cambio:** `areas-niveles-proyectos-mvp1`. Delta obligatorio por el retiro del enum `Role`.
> **Es la rotura más dura de todo el retiro, y la única que pone la suite en rojo por sí sola.**
> `openspec/specs/keycloak-realm/spec.md:97-102` tiene un scenario cuya verificación es
> `apps/backend/tests/unit/test_realm_roles_consistency.py`, que **importa `Role`** para comparar
> `[r.value for r in Role if r != Role.NONE]` contra el JSON del realm. Borrar el enum sin este
> delta no produce un test que falla: produce un **error de colección** al importar un símbolo que
> ya no existe.

## REMOVED Requirements

### Requirement: cinco-roles-presentes-en-el-realm

(Reason: el requirement existe para mantener sincronizados dos artefactos, y **uno de los dos
desaparece**. Su texto exige que el realm declare *"exactamente los 5 roles del PRD"* y que
*"coincidan con los valores de `Role` en `domain/value_objects/enums.py`"*; con el enum retirado la
segunda mitad no es verificable y la primera no tiene consumidor.

Hay además una razón independiente del rename, y ya era cierta antes de este cambio:
**los roles del realm no autorizan nada.** `openspec/config.yaml:13` declara que el backend emite
su propio token RS256 que lleva *"only iss/aud/sub/jti/iat/exp"* y que *"authorization is resolved
from Postgres per request, NOT from token claims"* (ADR-038). Los roles del realm ya eran
estructura sin consumidor de autorización; este delta no los mata, hace visible que ya estaban
muertos.)

(Migration:
1. `apps/backend/tests/unit/test_realm_roles_consistency.py` MUST **borrarse**, no adaptarse: no
   queda nada con qué comparar. Dejarlo importando `Role` rompe la colección de la suite entera.
2. La verificación inline del scenario de `:95` —el `python3 -c` que asevera que los 5 nombres están
   en `charts/mobeats-kb/realm/mobeats-realm.json`— MUST retirarse del gate.
3. **Qué pasa con el JSON del realm es una decisión de apply, no de este spec.** Dejar las
   declaraciones de rol vestigiales en el realm es inocuo (nadie las lee para autorizar); quitarlas
   es más limpio. Lo que MUST NOT ocurrir es que quede un gate afirmando que coinciden con un enum
   inexistente.
4. **No hay requirement de reemplazo, y es deliberado.** El sujeto del modelo nuevo —Área+Nivel o
   Admin— vive en Postgres, no en el IdP. Crear un requirement que replique Áreas o Niveles como
   roles de Keycloak reintroduciría exactamente la duplicación que este delta cierra, y además
   chocaría con que el IdP de dev/cloud es Google Workspace, no Keycloak (`config.yaml:13`).)

---

## Nota de alcance (NO normativo)

Este delta **no toca** el resto de `keycloak-realm`: el import del realm, el volumen, el cliente y
los demás requirements siguen vigentes sin cambios. Keycloak sigue siendo el IdP local; lo que se
retira es la afirmación de que sus roles espejan un enum de autorización del backend.
