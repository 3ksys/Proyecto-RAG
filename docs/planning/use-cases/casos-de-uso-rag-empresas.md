# Casos de uso para el RAG con referencias de mercado

> **Documento histórico.** Los casos de uso vigentes están en
> [`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`](../../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md); ver [`README.md`](README.md).

> Fuente: relevamiento del equipo de análisis (PDF "RAG para Empresas: Casos de usos", convertido 2026-08-04).
> Nota: las referencias del documento original eran hipervínculos; todas las URLs fueron restauradas sobre el texto visible.
> Las columnas **Complejidad** y **Notas** provienen del análisis técnico por grupo (docs `01`-`06` de esta
> carpeta, contra la release v0.11.0) — el detalle completo de cada caso está en el documento del grupo.

Cada caso de uso está pensado desde dos ejes: el **ÁREA** (soporte, comercial, RRHH, etc.) y la **AUDIENCIA** (equipo interno de Tekiio vs. cliente final de Tekiio). Al final del documento hay una sección aparte de funcionalidades transversales de plataforma, que no son casos de uso puntuales sino capacidades que habilitan varios casos de uso a la vez.

## 1. Soporte técnico y atención al cliente

→ Análisis detallado: [01-soporte-tecnico-atencion-cliente.md](./01-soporte-tecnico-atencion-cliente.md)

| Caso de uso | Audiencia | Referencia | Complejidad | Notas |
| --- | --- | --- | --- | --- |
| Búsqueda inteligente sobre documentación técnica de implementaciones NetSuite anteriores | Interno | [Glean](https://www.glean.com) | S/M | Casi el producto actual; falta conector Drive automático y OCR. Candidato a primera propuesta |
| Mesa de ayuda post-implementación del lado del cliente: primer nivel automático, segundo nivel escala a un consultor humano | Cliente final | [Intercom Fin](https://www.intercom.com/fin) | L/XL | Bloqueado por BB2 (identidad de cliente externo) + BB1 (conversación) + BB5 (workflow de escalado) |
| Sugerencia de artículos de la base de conocimiento al consultor mientras redacta la respuesta a un ticket | Interno | [InvGate AI Hub](https://invgate.com/es/service-desk/ai/) | M | El RAG reutiliza piezas existentes; el bloqueo real es la integración de ticketing (BB4) — decisión de producto previa |
| Agente virtual integrado en Slack, Teams o WhatsApp para consultar sin salir del flujo de trabajo | Interno | [InvGate](https://invgate.com/es) | L por canal | Requiere BB3: conectores de canal desde cero + auth de servicio headless (hoy solo OIDC humano) |
| Detección de riesgo de incumplimiento de SLA en tickets abiertos, con alerta anticipada | Interno | [InvGate AI Hub](https://invgate.com/es/service-desk/ai/) | XL | Analytics predictivo sobre datos de ticketing, no RAG; el más alejado del producto — evaluar pertinencia primero |
| Soporte omnicanal que mantiene el contexto completo de la cuenta entre canales (email, chat, Slack Connect) | Cliente final | [Pylon](https://www.usepylon.com) | XL | Combina los gaps de los casos 2 y 4 + modelo de cuenta cross-canal; abordarlo al final |
| Resumen automático del historial de conversaciones de un cliente antes de que un consultor tome el caso | Interno | [Fini](https://www.usefini.com) | M (S mínima) | La generación ya existe; bloqueado por BB1 (modelo de conversación). Variante sobre transcripts adelantable como S |

## 2. Comercial, preventa y marketing

→ Análisis detallado: [02-comercial-preventa-marketing.md](./02-comercial-preventa-marketing.md)

| Caso de uso | Audiencia | Referencia | Complejidad | Notas |
| --- | --- | --- | --- | --- |
| Responder RFPs y cuestionarios técnicos reutilizando propuestas anteriores, fichas de producto y casos de éxito | Interno | [Loopio](https://www.loopio.com) | L | Bloqueado por BB6 (`/documents/generate` es un stub) + BB7 (retrieval cross-project) |
| Nivel de confianza visible en cada respuesta generada para un RFP, con la fuente citada | Interno | [Arphie](https://www.arphie.ai) | S | Casi resuelto: `/query` ya devuelve `confidence` + `sources`. Ojo: es señal de retrieval, NO de faithfulness |
| Asistente "Go/No-Go": ante un RFP nuevo, resume alcance y marca riesgos comparando con proyectos similares ya hechos | Interno | [Arphie](https://www.arphie.ai) | XL | Requiere BB7 + BB8 + BB9 + un modelo de "outcome" de proyecto que no existe |
| Resumen automático de RFPs largos (100+ páginas) antes de que el equipo arranque a responder | Interno | [Arphie](https://www.arphie.ai) | M/L | La ingesta ya soporta PDFs grandes; falta el modo "documento completo" (BB8). Autocontenido, buen candidato |
| Calificación automática de leads entrantes, con respuesta y agenda de reunión en minutos | Interno | [Digital Metrics (Argentina)](https://digitalmetrics.com.ar/inteligencia-artificial-empresas/) | XL | Ajeno al núcleo RAG (canal de captura + scoring + calendario, BB11); evaluar pertinencia de producto primero |
| Preparación de reuniones comerciales cruzando historial de CRM con propuestas anteriores a esa cuenta | Interno | [Glean (vertical Professional Services)](https://www.glean.com) | XL | Cero trazas de CRM en el código (BB10) + BB7 + modelo de cuenta; decisión previa: ¿qué CRM? |

## 3. Onboarding y RRHH (empleados de Tekiio)

→ Análisis detallado: [03-onboarding-rrhh.md](./03-onboarding-rrhh.md)

| Caso de uso | Audiencia | Referencia | Complejidad | Notas |
| --- | --- | --- | --- | --- |
| Onboarding, convenios, licencias, políticas de viáticos y respuestas a consultas frecuentes del personal | Interno | [Factorial](https://factorial.es) | S/M | PoC sin código: "RRHH como Project" (workaround BB12). RRHH está fuera del alcance del PRD — decisión de alcance previa |
| Agente que acompaña al empleado durante todo su ciclo de vida en la empresa, no solo la primera semana | Interno | [Lara AI](https://www.meetlara.ai) | XL | Requiere BB14 (historial por usuario) + eventos de ciclo de vida que viven en un HRIS externo; evaluar pertinencia |
| Checklist personalizado de onboarding según el rol del empleado (consultor, PM, comercial) | Interno | [Crealia.ai](https://crealia.ai/agentes-de-ia/agente-ia-onboarding/) | L | Requiere BB15 (rol de trabajo ≠ Role de RBAC) + BB16 (primitiva de checklist, greenfield) |
| Detección proactiva de bloqueos o confusión en el onboarding, con alerta a RRHH | Interno | [Crealia.ai](https://crealia.ai/agentes-de-ia/agente-ia-onboarding/) | XL | Requiere BB16 + BB17 + BB18; OTel no sirve como señal (efímero y apagado). Evaluar pertinencia primero |
| Simulación de escenarios reales para entrenar consultores nuevos antes de tomar un cliente | Interno | [Coderhouse (referencia de práctica de mercado)](https://www.coderhouse.com/coderlibrary/onboarding-empleados-con-ia-empresas-tech-latam) | L | Barato en infra (BB19: el `LLMPort` ya lo permite); la decisión sensible es cuánto relajar el grounding. Paralelizable |

## 4. Onboarding del cliente a la implementación

→ Análisis detallado: [04-onboarding-cliente-implementacion.md](./04-onboarding-cliente-implementacion.md)

Este bloque es distinto al anterior: acá el usuario es el cliente de Tekiio completando su checklist/cuestionario de implementación, no un empleado de Tekiio. La información es específica de la carpeta de ese cliente, por lo que el control de permisos por carpeta es un requisito, no un detalle menor.

| Caso de uso | Audiencia | Referencia | Complejidad | Notas |
| --- | --- | --- | --- | --- |
| Agente que ayuda al cliente a completar su checklist/cuestionario: qué campos hay que cargar y cómo sigue el proceso | Cliente final | [Engageware (Customer Self-Service)](https://engageware.com/customer-self-service/) | L | Bloqueado por BB2 + BB21 (checklist con actor externo); MVP (S) con RAG puro sobre el manual apenas BB2 exista |
| El agente conoce la implementación puntual de ese cliente a partir de lo cargado en su propia carpeta, con acceso restringido a esa carpeta únicamente | Cliente final | [Onyx (patrón de RAG con permisos por documento)](https://onyx.app) | L | Caso ancla del grupo: la mecánica de aislamiento ya es correcta; bloqueado solo por BB2 + BB20 (RLS por proyecto) |
| Seguimiento del progreso del propio onboarding, con visibilidad de qué falta, sin preguntarle al consultor | Cliente final | [Engageware (Customer Self-Service)](https://engageware.com/customer-self-service/) | M | Vista de solo lectura del estado de BB21 (depende del caso anterior); no requiere retrieval ni LLM |
| Mesa de ayuda post-implementación del lado del cliente, con escalado a un consultor cuando el caso lo requiere | Cliente final | [Pylon](https://www.usepylon.com) | L/XL (M/L en el grupo) | Mismo caso funcional que grupo 1 caso 2; más barato si se ordena después de los casos 1-3 (BB2 ya resuelto) |

## 5. Legal y compliance

→ Análisis detallado: [05-legal-compliance.md](./05-legal-compliance.md)

| Caso de uso | Audiencia | Referencia | Complejidad | Notas |
| --- | --- | --- | --- | --- |
| Búsqueda semántica sobre contratos y políticas con cita exacta (ej. "¿qué clientes tienen cláusula de penalización por SLA?") | Interno | [Ironclad](https://ironcladapp.com) | S/M simple; XL exhaustiva | La variante Q&A simple es casi gratis; la pregunta de ejemplo exige escaneo exhaustivo (BB23) + BB7 + cita a nivel cláusula (BB24) — el RAG top-k no la garantiza |
| Base normativa consultable para acelerar auditorías (ISO 27001 u otras certificaciones) | Interno | [Intway (caso de uso descripto en su guía de RAG)](https://intway.com.ar/insights/inteligencia-artificial/ia-para-empresas-como-aplicar-inteligencia-artificial-sobre-datos-propios-con-rag) | S/M | Candidato de entrada; mismo workaround "Normativa como Project" (BB12) que RRHH |
| Consulta de contratos e información de la carpeta de un cliente puntual (con control de acceso por permisos) | Interno | [Ironclad](https://ironcladapp.com) | S (a); M/L (b) | Variante (a) membership por proyecto: casi gratis, ya existe. Variante (b) rol legal org-wide: requiere BB7 (RBAC agregado) + BB15 |
| Extracción automática de fechas clave, partes, contrapartes, montos, monedas y tipo de contrato, con reportes en tiempo real | Interno | [Ironclad](https://ironcladapp.com) | L | Consumidor directo de BB9 (extracción) + BB25 (metadata de contrato persistida + reporting, nuevo) |
| Alerta automática de contratos próximos a vencer o renovarse | Interno | [Ironclad](https://ironcladapp.com) | M/L | Depende de BB25 (caso anterior) + BB26 (scheduler de negocio, inexistente) + canal de notificación |
| Trazabilidad de por qué se aceptó o rechazó una cláusula en negociaciones anteriores con ese cliente | Interno | [GC AI](https://gc.ai) | XL | El versionado actual es frágil (BB27: MinIO sobrescribe, OpenSearch borra) + falta la correspondencia (BB28); ¿corresponde a un CLM dedicado? |
| Registro de auditoría consultable en lenguaje natural: quién aprobó qué y cuándo | Interno | [InvGate (módulo de auditorías y compliance)](https://invgate.com/es) | XL | El workflow de aprobación (BB29) no existe en ningún nivel — el dato hay que construirlo antes de poder auditarlo; evaluar pertinencia |

## 6. Desarrollo e IT

→ Análisis detallado: [06-desarrollo-it.md](./06-desarrollo-it.md)

| Caso de uso | Audiencia | Referencia | Complejidad | Notas |
| --- | --- | --- | --- | --- |
| Runbooks, decisiones de arquitectura, postmortems e historial de incidencias consultable en lenguaje natural | Interno | [Rootly](https://rootly.com) | S/M docs; M/L incidencias | Variante documental casi gratis (workaround BB12); las incidencias requieren BB31 (conector OpenProject: schema listo, cliente HTTP sin construir) |
| Antes de investigar un bloqueo nuevo, el agente revisa si ya pasó algo similar antes en el historial | Interno | [Rootly / incident.io](https://rootly.com) | S (M/L con canal) | Cero capacidad RAG nueva; el gap es 100% de dato (BB31) y de canal de trabajo (BB3, opcional para un MVP web) |
| Asistente que responde "¿por qué se tomó esta decisión?" señalando el documento o discusión original | Interno | [Glean](https://www.glean.com) | S (M/L discusión) | Sobre ADRs/docs ya ingeridos, prácticamente ya existe. La "discusión original" requiere BB35 (transcripción, 0% funcional) o BB28 |
| Identificación de expertise interna: "¿quién resolvió algo parecido a esto antes?" | Interno | [Glean](https://www.glean.com) | L/XL | `author` no existe en el código (solo en el PRD) + agregación persona-céntrica sin precedente (BB32); decisión de privacidad ANTES de invertir |

## Funcionalidades transversales de plataforma

→ Mapeo detallado: [06-desarrollo-it.md §3](./06-desarrollo-it.md)

Estos no son casos de uso puntuales, sino capacidades del RAG que habilitan varios casos de uso a la vez, en distintas áreas.

| Caso de uso | Audiencia | Referencia | Complejidad | Notas |
| --- | --- | --- | --- | --- |
| Adaptar el mismo contenido documental a distintos idiomas sin duplicar la base de conocimiento | Transversal | [Glean (soporte multiidioma)](https://www.glean.com) | S/M (afinamiento) | Parcialmente funcional HOY: BGE-M3 es cross-lingual ES/EN. Falta BB33: detección de idioma en ingesta + instrucción de idioma de respuesta + benchmark |
| Chats o hilos de consulta compartidos entre roles o áreas, para no repetir la misma pregunta dos veces | Transversal | [Pylon (contexto de cuenta compartido)](https://www.usepylon.com) | — (depende de BB1+BB14) | No existe historial server-side en ningún nivel; agrega además control de acceso multi-participante que BB1/BB14 no cubrían |
| Preguntas introductorias distintas según el rol de quien entra al chat (consultor, comercial, cliente) | Transversal | [Onyx (agentes/personas custom)](https://onyx.app) | — (depende de BB15) | El `LLMPort` ya acomoda prompts por invocación; falta BB15 + capa de selección de prompt por persona. Audiencia "cliente" requiere además BB2 |
| Evaluación de las consultas hechas y ajuste de la base documental por área, con métricas y KPIs de calidad | Transversal | [Guru](https://www.getguru.com) | — (BB34, greenfield) | RAGAS hoy es un script offline de 3 ejemplos; se necesita historial de interacciones + evaluación continua + tablero de KPIs |
