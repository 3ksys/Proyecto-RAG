# Solicitud a IT / Seguridad de Tekiio — acceso de lectura a Google Drive para la Knowledge Base

| | |
|---|---|
| **Versión** | 4.0.0 |
| **Fecha** | 10 de septiembre de 2026 |
| **Solicita** | Mobeats — plataforma Knowledge Base (KB) |
| **Requiere** | Un administrador de **Google Cloud** de Tekiio y, según la opción, uno de **Workspace** |
| **Clasificación** | Confidencial |

> La Knowledge Base necesita **leer** las carpetas de Drive que Tekiio vincule, para incorporar
> documentos nuevos y actualizados sin trabajo manual. Hoy se suben a mano, uno por uno.
>
> **Se presentan cuatro caminos y Tekiio elige uno.** Dan el mismo resultado funcional y difieren en
> cuánto permiso otorgan y cuánto trabajo operativo cuestan. §2 tiene el árbol de decisión; **la
> elección depende de dos datos que solo Tekiio tiene** y que se verifican en minutos.
>
> **La identidad que lee Drive la crea y la administra Tekiio, en su propio proyecto de Google
> Cloud, y Mobeats no guarda ninguna credencial** (§4).

---

## 1. Qué se pide, y qué no se pide nunca

**Se pide:** acceso de **solo lectura** a las carpetas que Tekiio vincule. Un único scope:
`https://www.googleapis.com/auth/drive.readonly`.

**No se pide, en ninguna de las cuatro opciones:**

- Permiso de **escritura**. La plataforma no puede escribir, modificar, mover, renombrar ni borrar
  nada en Drive, ni por un error de programación.
- Acceso a **Gmail, Calendar, Contacts** ni a ninguna otra API de Workspace.
- Capacidad de **administrar** usuarios, grupos o configuración de Workspace.
- Capacidad de **iniciar sesión interactivamente** como una persona.

> **Consecuencia de producto que conviene conocer.** Cuando una carpeta queda vinculada, los
> permisos de Drive de los archivos que están dentro **dejan de gobernar quién puede consultar su
> contenido**: pasa a decidirlo la matriz de Área y sensibilidad de la plataforma. **Vincular una
> carpeta es un acto de clasificación.** Por eso conviene vincular carpetas cuyo contenido ya esté
> homogéneamente clasificado — una carpeta que mezcla material público con confidencial no se puede
> vincular correctamente a ninguna de las tres sensibilidades.

---

## 2. Qué opción corresponde

```
¿Existe una Unidad compartida con la documentación?
│
├── SÍ ─────────────────────────────────────► OPCIÓN A   (la de menor permiso)
│
└── NO — está en «Mi unidad» de personas
    │
    └── ¿El compartido externo permite compartir con una dirección
        terminada en `gserviceaccount.com`?
        │
        ├── SÍ ───────────────────────────────► OPCIÓN B
        │
        └── NO ───────────────────────────────► OPCIÓN C
                                                (o D, si no se quiere
                                                 trabajo de compartido)
```

**Las dos preguntas se verifican en la Admin Console:**

| Pregunta | Dónde |
|---|---|
| ¿Hay unidades compartidas? | `Drive and Docs → Manage shared drives` |
| ¿Cómo está el compartido externo? | `Drive and Docs → Sharing settings` |

Si la realidad es **mixta**, no hay que elegir una sola: la plataforma soporta más de una opción en
simultáneo.

---

## 3. Las cuatro opciones

| | **Admin de Workspace** | **Trabajo de compartido** | **Secreto que guarda Mobeats** | **Alcance** | **Quién aplica el límite** | **Licencia extra** |
|---|---|---|---|---|---|---|
| **A** — Unidad compartida | Sí, 1 vez por unidad | 🟢 Ninguno | 🟢 Ninguno | Solo esa unidad | 🟢 **Google** | 🟢 No |
| **B** — Compartido por carpeta | 🟢 **No** | 🔴 1 vez por carpeta, su dueño | 🟢 Ninguno | Solo lo compartido | 🟢 **Google** | 🟢 No |
| **C** — Cuenta interna dedicada | 🟢 **No** | 🔴 1 vez por carpeta, su dueño | 🔴 **Sí** | Solo lo compartido | 🟢 **Google** | 🔴 Sí |
| **D** — Delegación de dominio | 🔴 **Super Admin** | 🟢 Ninguno | 🟢 Ninguno | 🔴 **Todo el Drive del dominio** | 🔴 Código de Mobeats | 🟢 No |

**La fila que decide es «quién aplica el límite».** En A, B y C el alcance lo impone Google. En D lo
impone software de Mobeats.

**A — Unidad compartida.** Tekiio agrega la cuenta de servicio como **Lector** de la unidad
(`Drive and Docs → Manage shared drives → Manage members`). Es la de menor permiso: la identidad ve
esa unidad y **nada más**, sin forma de alcanzar otro contenido. Además el contenido es **propiedad
de la organización**, así que no se pierde ni queda huérfano cuando alguien deja Tekiio — un riesgo
real y silencioso en «Mi unidad». El alcance efectivo es **enumerable**: la lista de miembros.
*Estructura sugerida: una Unidad compartida por Área, con las tres carpetas de sensibilidad
adentro.* Requiere un administrador de dominio y está sujeto al setting de acceso de usuarios
externos a unidades compartidas.

**B — Compartido por carpeta.** Cada dueño comparte su carpeta con la cuenta de servicio, en modo
Lector, una sola vez: propaga a subcarpetas y archivos futuros. **No interviene ningún administrador
de Workspace.** Dos advertencias: la dirección de una cuenta de servicio es externa a
`tekiio.com.ar`, y **`gserviceaccount.com` no se puede agregar a una lista de dominios de
confianza** — Google declara esos dominios incompatibles con esa función, así que una allowlist no
se resuelve con una excepción. Los shares figuran como externos y pueden disparar alertas de
prevención de pérdida de datos.

**C — Cuenta interna dedicada.** Tekiio crea un usuario sin uso humano —por ejemplo
`kb-sync@tekiio.com.ar`—, los dueños comparten cada carpeta con esa dirección, y una única vez
alguien autoriza a la Knowledge Base desde esa cuenta. Al ser interna, **es inmune a la política de
compartido externo**, que es el problema que resuelve. La auditoría es trivial: todos los accesos
aparecen como un único actor. **Es la única opción en la que Mobeats custodia una credencial de
Tekiio** — una credencial de renovación es un secreto portador por definición y tiene que existir
almacenada. Vive en un gestor de secretos externo, nunca en el repositorio ni en imágenes ni en
logs. Tekiio la revoca por tres vías independientes: revocar el acceso de la app, restablecer la
contraseña, o suspender la cuenta.

**D — Delegación de dominio. No recomendada.** `Security → Access and data control → API controls →
Domain-wide delegation`, con el **ID numérico** de la cuenta de servicio y el scope de solo lectura.
Su única ventaja es real: **cero trabajo de compartido, para siempre**. Pero **la delegación de
dominio no se puede acotar** a una unidad organizativa, a un subconjunto de usuarios ni a un
conjunto de carpetas: habilita leer Drive **en nombre de cualquier usuario de `tekiio.com.ar`, sin
su consentimiento y sin notificarlo**. En consecuencia, la restricción de a quién y a qué accede la
plataforma sería **política de Mobeats implementada en código, no un control de Google**. Lo
declaramos así porque presentarlo de otra forma sería inexacto. Si Tekiio la elige, Mobeats se
compromete a impersonar exclusivamente a quien vinculó cada carpeta y solo dentro de ella, y los
cambios de delegación quedan en Admin log events y las impersonaciones en Cloud Audit Logs.

**Revocación: inmediata y unilateral de Tekiio en las cuatro.** Se corta el acceso sin coordinar con
Mobeats. El contenido ya incorporado sigue consultable; la sincronización se detiene y la pantalla
del Área muestra el error. No hay pérdida de datos y es reversible.

---

## 4. Quién controla qué, y por qué Mobeats no guarda credenciales

**La cuenta de servicio la crea y la administra Tekiio, en su propio proyecto de Google Cloud** — el
mismo donde ya vive el OAuth client del inicio de sesión. Mobeats no tiene ni pide un proyecto
propio.

Y aun así **Mobeats no almacena ninguna credencial**, mediante *Workload Identity Federation*: la
infraestructura de la Knowledge Base corre en Kubernetes sobre AWS y ya obtiene identidades de nube
sin claves, asumiendo su rol por federación. Tekiio configura **una sola vez** un *Workload Identity
Pool* en su proyecto con proveedor AWS, ligado al rol que ese clúster ya usa, y le otorga permiso
para impersonar la cuenta de servicio. El proceso obtiene credenciales de **vida corta** al usarlas:
**ninguna clave sale del proyecto de Tekiio.** Lo que Tekiio necesita de Mobeats no es sensible —el
identificador de la cuenta de AWS y el ARN del rol—.

| | |
|---|---|
| **Tekiio controla la identidad** | Crearla, rotarla, deshabilitarla, borrarla |
| **Tekiio controla el acceso** | Qué carpetas o unidades ve esa identidad |
| **Mobeats no guarda nada** | Ninguna clave, ningún token. Nada que rotar ni que filtrar |

La combinación es deliberada: **Tekiio conserva el control completo Y Mobeats no custodia
credenciales.** No hay que elegir entre las dos.

**Si Tekiio prefiere no configurar la federación**, la alternativa es entregarnos una clave privada
de la cuenta de servicio: funciona, pero es un secreto permanente hasta su rotación y por eso no es
lo que proponemos.

> **Qué es una «cuenta de servicio».** Una dirección como
> `kb-drive-reader@…iam.gserviceaccount.com`. Parece un correo pero **no tiene casilla** (no recibe
> nada), **no tiene contraseña** (nadie puede iniciar sesión y navegar el Drive) y **solo la usa
> software**. Si se compartiera el correo de un empleado, una **persona** podría abrir Drive y
> navegar todo a mano; con una cuenta de servicio solo el proceso puede leer, y solo lo que está
> programado para leer.

---

## 5. Dos decisiones de retención que Tekiio debe tomar

Dependen de la política de retención y de las obligaciones legales de Tekiio, así que **Mobeats no
puede elegirlas**. Se documentan para que se decidan explícitamente, no por omisión.

### 5.1 Un documento desaparece de Drive: ¿se conserva la copia o se destruye?

**Obligación técnica de Mobeats, que no es una decisión de Tekiio.** La API de Drive informa **con
la misma señal** el borrado de un archivo y la pérdida de acceso a él (*«removed… for example by
deletion or loss of access»*): un dueño que deja de compartir una carpeta produce el mismo evento
que un borrado real. Mobeats se compromete a **distinguir los dos casos antes de actuar** y a
**nunca tratar una pérdida de acceso como un borrado**.

**En las tres opciones el documento deja de ser consultable de inmediato** — eso es la parte de
seguridad y no se negocia. Lo único que se decide es el destino de la **copia cruda**.

| | Copia cruda | A favor | En contra |
|---|---|---|---|
| **R1** | Se destruye ya | Cumple una obligación **estricta** de eliminación | **Irreversible.** Un borrado accidental en Drive destruye la copia de la KB |
| **R2** | Se retiene indefinidamente | **Reversible** | Sobrevive al borrado en Drive; incompatible con una obligación de eliminación |
| **R3** | Se retiene **N** días y se destruye | Balance | Hay que fijar **N** |

**Recomendamos R3, con N sugerido de 30 días.** Y necesitamos saber explícitamente **si existen
obligaciones de eliminación a pedido** —de un titular de datos, de un cliente o contractuales—,
porque eso fuerza R1 y cambia el diseño.

### 5.2 Un documento se mueve entre carpetas de distinta sensibilidad: ¿se reclasifica solo?

Mover un archivo de `Confidencial/` a `Público interno/` **cambia quién puede consultarlo**.

| | Comportamiento | Riesgo |
|---|---|---|
| **M1** | Automático siempre | Un arrastre accidental **publica material confidencial** |
| **M2** | Hacia más restrictivo automático; hacia menos restrictivo espera confirmación de un Administrador | Un movimiento legítimo espera |
| **M3** | Nunca automático | Fricción alta, incluso cuando reduce el riesgo |

**Recomendamos M2.** Reducir la exposición es siempre seguro; aumentarla exige confirmación humana.
El error barato es que un documento quede **menos** visible de lo que corresponde, nunca más.

---

## 6. Preguntas

Las dos primeras son **el bloqueante** y se verifican en minutos.

| # | Pregunta |
|---|---|
| **1** | ¿Cuál es la política de **compartido externo** de Drive? ¿Está restringida a dominios de confianza? ¿Está permitido el acceso de usuarios externos a unidades compartidas? |
| **2** | ¿Existe hoy alguna **Unidad compartida** con documentación, o todo está en «Mi unidad» de personas? ¿Es mixto? |
| 3 | Si no hay unidades compartidas, ¿hay disposición a **crearlas** y mover la documentación? Habilita la Opción A |
| 4 | ¿Quién administra el **proyecto de Google Cloud** y puede crear ahí la cuenta de servicio? Es la primera acción de todas |
| 5 | ¿Tekiio acepta configurar la **federación** descrita en §4? Es lo que permite que Mobeats no guarde ninguna credencial |
| 6 | ¿Hay disposición a **crear un usuario con licencia** de uso no humano? Condición de la Opción C |
| 7 | ¿Hay política interna que **prohíba** la delegación de dominio? Descarta la Opción D de entrada |
| 8 | **§5.1** — ¿R1, R2 o R3? Si es R3, ¿cuánto vale **N**? ¿Existen obligaciones de eliminación a pedido? |
| 9 | **§5.2** — ¿M1, M2 o M3? |
| 10 | ¿Con qué **frecuencia de revisión** de accesos quiere contar Tekiio? |

---

## 7. Resumen

| | |
|---|---|
| **Se pide** | Solo lectura de las carpetas que Tekiio vincule. Un scope: `drive.readonly` |
| **Dueño de la identidad** | **Tekiio**, en su propio proyecto de Google Cloud (§4) |
| **Secretos que guarda Mobeats** | **Ninguno** en A, B y D. Solo la Opción C exige custodiar una credencial |
| **Recomendación** | **A** si hay unidad compartida; **B** si no la hay; **C** si el compartido externo está bloqueado |
| **No recomendada** | **D** — la única cuyo límite de alcance no lo aplica Google |
| **Bloqueante** | Preguntas **1 y 2** de §6 |
| **Pendiente de decidir** | §5.1 y §5.2. Recomendamos **R3** y **M2** |
| **Revocación** | Inmediata y unilateral de Tekiio en las cuatro, sin pérdida de datos |
