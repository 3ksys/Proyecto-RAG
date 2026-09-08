# Estimación AWS — ambiente `prod` del KB

| Campo | Valor |
|---|---|
| Fecha | **2026-09-08** |
| Versión | **1.1.0 — estimación de INFRAESTRUCTURA** |
| Región | `us-east-1` |
| VPC destino | **`tekiio-prod-vpc`** (`vpc-0d505bbc164657166`, `10.2.0.0/16`) — ya existe |
| Base de precios | **La factura real de agosto 2026** donde el servicio es el mismo que en dev; precio de lista donde el tamaño cambia. Cada línea dice cuál usa |
| Relevamiento de origen | [`aws-dev-relevamiento-y-costos-2026-09-08.md`](aws-dev-relevamiento-y-costos-2026-09-08.md) |

> **Alcance: solo infraestructura.** El costo de **modelos NO se cotiza en esta versión**
> (decisión del usuario, 2026-09-08): está en revisión y se están evaluando alternativas antes
> de comprometer ese gasto. **El total de abajo NO es el costo del ambiente** — le falta una
> línea que muy probablemente sea la mayor de todas. Ver §3.2.
>
> Las líneas de infraestructura son firmes en su método, pero **tres dependen de decisiones que
> todavía no se tomaron** y están marcadas como tales.

---

## 1. Parámetros

| Parámetro | Valor | Origen |
|---|---|---|
| Usuarios registrados | 100 | Decisión del usuario, 2026-09-08 |
| Consultas por usuario/día | 50 | Decisión del usuario |
| **Volumen** | **5.000/día ≈ 110.000/mes** (22 hábiles) | Derivado |
| **Concurrencia real** | **~0,6 sostenida, ~3 en ráfaga** | Ley de Little: 0,28 req/s × 2 s de P95 |
| SLA | **99,9%** | `prd-knowledge-platform-v1.0.0.md:445` — ya comprometido |
| Aislamiento | Cluster EKS propio en `tekiio-prod-vpc` | Decisión del usuario |

---

## 2. Tres cosas que hay que resolver antes de aplicar

Ninguna es de costos, pero las tres condicionan el número.

### 2.1 El IaC no puede construir el Multi-AZ que este SLA exige

`OpenSearch` y `ElastiCache` tienen la alta disponibilidad **hardcodeada en `false`**, sin depender
del entorno — ver §1.1 del relevamiento. **RDS sí está parametrizado.** Un `apply` con
`environment = "prod"` hoy produciría una base Multi-AZ con buscador y cache de un solo nodo.

**Esta estimación cotiza el prod que el SLA pide, no el que el código produce hoy.** La diferencia
son ~US$ 70/mes en estas dos líneas, pero el problema es la disponibilidad, no la plata.

### 2.2 La VPC de prod tiene solo 2 zonas de disponibilidad

`tekiio-prod-vpc` tiene 4 subredes: pública y privada en **`us-east-1a`** y **`us-east-1b`**. Eso
acota qué puede significar Multi-AZ:

- **RDS Multi-AZ**: funciona con 2 AZs. Sin problema.
- **ElastiCache** con réplica en la otra AZ: funciona con 2. Sin problema.
- **OpenSearch**: el SLA de 99,9% de AWS para OpenSearch **exige 3 AZs y masters dedicados**. Con 2
  AZs, el dominio queda por debajo de esa cobertura contractual.

**Es una decisión de arquitectura, no de presupuesto**: o se agrega una tercera subred privada en
`us-east-1c`, o se acepta que OpenSearch no está cubierto por el SLA de AWS y se documenta.

### 2.3 Hay un solo NAT Gateway en la VPC de prod

`nat-041c95c5ec5a7c527`, en `us-east-1a`. Si esa zona cae, **las subredes privadas de la otra AZ se
quedan sin salida** — el cómputo sigue vivo pero no puede llamar a Bedrock, que es el corazón del
producto. Un segundo NAT en `us-east-1b` son **+US$ 33/mes** y es la compra de disponibilidad más
barata de toda la tabla.

---

## 3. La estimación

### 3.1 Infraestructura

| Línea | Dimensionado | US$/mes | Base del precio |
|---|---|---:|---|
| **EKS control plane** | 1 cluster propio | **73,00** | **Medido**: 68,45 / 685 h = $0,0999/h × 730 |
| **Cómputo** | **2 × `m7g.large`**, uno por AZ | **119,14** | **Medido**: 55,92 / 685 h = $0,0816/h × 730 × 2 |
| **RDS** | `db.t4g.medium` **Multi-AZ**, 100 GB gp3 | **117,90** | Medido single-AZ ($47,45) × 2 + storage 100 GB × $0,115 × 2 |
| **OpenSearch** | **2 × `t3.small.search`** + 20 GB c/u | **55,80** | Medido ($26,28 + EBS) × 2 |
| **ElastiCache** | `cache.t4g.micro` **primary + réplica** | **17,52** | **Medido**: 8,76 × 2 |
| **ALB** | 1, compartido api+frontend por IngressGroup | **20,00** | Medido 15,44 en dev + margen de LCUs |
| **NAT Gateway** | **1 existente** (ver §2.3 por el segundo) | **32,85** | **Medido** |
| IPs públicas | 3 × $3,65 | 10,95 | **Medido** |
| CloudWatch | Logs de control plane + apps | ~25,00 | Estimado desde los ~13 de dev |
| S3, ECR, KMS, Secrets, Route 53 | | ~12,00 | Medido en dev, con margen |
| **Subtotal infraestructura** | | **~484** | |

### 3.2 Modelos (Bedrock) — **NO cotizado**

**Deliberadamente sin cifra.** Se está evaluando el enfoque de modelos antes de comprometer ese
gasto, así que poner un número acá lo volvería una referencia que alguien citaría como si
estuviera decidido.

Lo que sí está establecido y **no depende de qué modelo se elija** vive en **§4.bis del
[relevamiento](aws-dev-relevamiento-y-costos-2026-09-08.md)**: la forma de la cadena —el
`validator` **no** está en el camino de consulta, contarlo triplica cualquier estimación—, el
dial que la gobierna (`top_k` × `chunk_size` = ~5.120 tokens de contexto), y el piso medido con
corpus vacío.

**Advertencia que no se puede omitir**: con el corpus cargado, esta línea es **muy probablemente
la mayor del ambiente**, por encima de toda la infraestructura junta. Leer el subtotal de abajo
como el costo de producción sería un error de orden de magnitud.

**Cómo se cierra**: la aplicación ya registra `input_tokens` y `output_tokens` por consulta
(`api/schemas/query.py:38-40`) y `pricing.py` ya calcula el costo con la tabla real de tarifas.
Con fuentes ingestadas, **quince consultas representativas alcanzan** para reemplazar esta
sección por una medición. No hay que instrumentar nada.

### 3.3 Subtotal

| | US$/mes |
|---|---:|
| Infraestructura | **~484** |
| Modelos | **no cotizado** (§3.2) |
| **Subtotal** | **~484 — NO es el costo del ambiente** |

---

## 4. Lo que NO se cotizó, y por qué

| Concepto | Motivo |
|---|---|
| **CloudFront y WAF** | **La cotización anterior los incluía por US$ 60/mes y el IaC no los declara en ningún lado.** Si se quieren, son una decisión de arquitectura primero |
| Red (VPC, subredes, tablas de ruteo) | Ya existe y ya se paga. Este repo **no crea red** |
| Horas de implementación | Fuera de alcance: esto es consumo recurrente |
| Staging | El PRD lo define (`:444`) y no está en esta estimación |
| Backups más allá del free tier de RDS | Depende de la política de retención, que no está definida |

---

## 5. Las palancas, ordenadas por lo que mueven

| Palanca | Ahorro | Qué se resigna |
|---|---:|---|
| **`top_k` de 10 a 5** | **sin cuantificar** — corta el contexto ~a la mitad | Menos evidencia por respuesta |
| Savings Plans / Reserved a 1 año | ~100/mes | Compromiso de permanencia |
| RDS single-AZ | ~59/mes | **Rompe el SLA.** No es una palanca real con 99,9% comprometido |
| Node group con Spot para el worker | ~30/mes | Interrupciones en la ingesta, que es asíncrona y tolera reintentos |
| Borrar el módulo Cognito | **0** | Nada. Es deuda de infra, **no de costo** |

**La primera es casi con seguridad la mayor de todas, y no está en la infraestructura**: es una
constante de configuración. No se cuantifica acá porque depende de la línea que §3.2 deja
abierta, pero **su magnitud relativa no depende del modelo que se elija** — recorta el contexto
recuperado a la mitad, sea cual sea el proveedor.

---

## 6. Comparación con dev

| | dev | prod | Factor |
|---|---:|---:|---:|
| Infraestructura | ~268 | ~484 | **1,8×** |
| Modelos | ~0 (sin corpus) | no cotizado | — |

El factor de infraestructura es **1,8×**, no el 5× que sugeriría el salto a Multi-AZ, y la razón
es que **el control plane y el NAT no se mueven**: son US$ 106 que cuestan igual en los dos
ambientes. Solo los servicios de datos y el cómputo se duplican.

**No se calcula un factor total a propósito.** Un factor entre dos ambientes es el promedio de
tres regímenes que no se parecen —plano, escalonado y proporcional al uso— y usarlo para estimar
cualquier otra cosa reproduce el error que esta estimación existe para evitar. Con la línea de
modelos abierta, además, sería un promedio de algo incompleto.

---

## 7. Qué la haría firme

En orden de cuánto reduce la incertidumbre:

1. **Medir el costo real por consulta** contra corpus cargado. Es la línea que falta y muy
   probablemente la mayor; hoy es la menos apoyada en evidencia de todo el documento.
2. **Resolver §2.1** — parametrizar Multi-AZ en OpenSearch y ElastiCache. Sin eso, el prod que se
   construye no es el que se cotiza.
3. **Decidir §2.2** — tercera AZ para OpenSearch, o aceptar y documentar que queda fuera del SLA de
   AWS.
4. **Revisar la clase de RDS con carga real.** En dev, `db.t4g.medium` corre al **4,61% de CPU**, o
   sea que la clase actual no la eligió la carga. Prod tiene 5.000 consultas/día; puede necesitar
   más o puede sobrar, y hoy no hay dato para saberlo.
5. **Alinear el gate de k6.** Está en 200 VUs (`prd:292`) contra una carga real de ~3 concurrentes.
   Dimensionar para la carga real hace que el gate bloquee el deploy.

---

## Procedencia

Las líneas marcadas **Medido** se derivan de la factura de agosto 2026 dividiendo por las horas
efectivas, no de precio de lista. Las demás usan precio de lista de `us-east-1` y están marcadas
como estimadas. **Ninguna cifra de este documento sale de un mes de facturación parcial** — es el
defecto que invalidó la cotización anterior, que citaba junio (US$ 75, deploy a mitad de mes) para
afirmar "dev real ≈ US$ 300".
