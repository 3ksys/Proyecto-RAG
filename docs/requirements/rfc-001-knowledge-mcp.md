# RFC-001 — Knowledge MCP Server

| Campo | Valor |
|-------|-------|
| RFC | 001 |
| Título | Knowledge MCP Server — Integración AI nativa para proyectos Mobeats |
| Fecha | 16 de abril de 2026 |
| Estado | Proposed |
| Autor | Mobeats Software Factory |
| Fase objetivo | Fase 4 / Fase 5 (post-core) |
| Depende de | PRD v1.0.0 — Fases 0, 1, 2 completadas |

---

## 1. Contexto y Motivación

La Knowledge Platform expone una REST API que permite consultar la base de conocimiento de cada proyecto. Sin embargo, la integración vía REST requiere que cada aplicación o developer implemente explícitamente las llamadas, maneje auth, y gestione el contexto manualmente.

MCP (Model Context Protocol) es el protocolo abierto de Anthropic para conectar asistentes AI con fuentes de datos externas. Cualquier cliente MCP-compatible — Claude Code, Claude Desktop, Cursor, Zed, y otros — puede conectarse a un servidor MCP y tener acceso nativo a los datos durante el trabajo, sin salir del contexto del asistente.

**El problema que resuelve**: un developer trabajando en cualquier proyecto de Mobeats necesita acceder al historial de decisiones, specs, y documentación relevante. Hoy tiene que abrir otra herramienta, buscar, copiar y pegar. Con el MCP server, el asistente AI tiene acceso directo al conocimiento indexado y lo incorpora en su razonamiento de forma transparente.

---

## 2. Solución Propuesta

Construir un servidor MCP (`knowledge-mcp`) que actúe como **thin adapter** sobre la Knowledge Platform REST API existente. No contiene lógica de negocio propia — traduce tool calls del protocolo MCP en requests autenticados a la API.

### Arquitectura

```
Clientes MCP
├── Claude Code (.claude/settings.json)
├── Claude Desktop (claude_desktop_config.json)
├── Cursor / Zed / otros clientes MCP
         │
         ↓ MCP Protocol (stdio / SSE)
┌─────────────────────────────┐
│      knowledge-mcp          │
│  (Node.js o Python)         │
│  - Tool definitions         │
│  - Auth (PAT validation)    │
│  - Request translation      │
└─────────────────────────────┘
         │
         ↓ REST + JWT
┌─────────────────────────────┐
│  Knowledge Platform API     │
│  /api/v1/query              │
│  /api/v1/validate/test-case │
│  /api/v1/documents/generate │
│  /api/v1/projects           │
└─────────────────────────────┘
         │
         ↓
  RAG Engine / pgvector / OpenSearch
```

### Flujo de uso

```
Developer en Proyecto X, usando Claude Code:

1. Configura knowledge-mcp en .claude/settings.json con su PAT
2. Trabaja normalmente — Claude tiene acceso al knowledge server
3. Pregunta: "¿qué decidimos sobre el manejo de errores en el conector Drive?"
4. Claude llama internamente a search_knowledge(query, project_id)
5. El MCP server traduce a POST /api/v1/query con el JWT del developer
6. Retorna los chunks relevantes con fuentes citadas
7. Claude incorpora el contexto en su respuesta — sin salir del flujo de trabajo
```

---

## 3. Tools Expuestos

### 3.1 `search_knowledge`

Búsqueda semántica + léxica en la base de conocimiento de un proyecto.

```typescript
Tool: search_knowledge
Input: {
  query: string,           // Pregunta en lenguaje natural
  project_id: string,      // Proyecto a consultar
  filters?: {
    source_type?: ("google_drive" | "openproject" | "transcript" | "video")[],
    date_from?: string,    // ISO 8601
    date_to?: string
  }
}
Output: {
  answer: string,          // Respuesta generada por el LLM con contexto
  sources: [{
    id: string,
    url: string,
    type: string,
    excerpt: string,
    date: string
  }],
  confidence: number
}
```

### 3.2 `get_project_context`

Resumen ejecutivo del proyecto: fuentes activas, decisiones recientes, estado general.

```typescript
Tool: get_project_context
Input: {
  project_id: string
}
Output: {
  name: string,
  description: string,
  sources: [{
    id: string,
    type: string,
    last_ingested: string,
    document_count: number
  }],
  recent_decisions: string   // Resumen LLM de decisiones recientes
}
```

### 3.3 `list_projects`

Lista los proyectos accesibles para el usuario autenticado (respeta RBAC).

```typescript
Tool: list_projects
Input: {}
Output: {
  projects: [{
    id: string,
    name: string,
    role: string,            // Rol del usuario en este proyecto
    source_count: number
  }]
}
```

### 3.4 `validate_test_case`

Valida un caso de prueba contra las especificaciones indexadas del proyecto.

```typescript
Tool: validate_test_case
Input: {
  project_id: string,
  test_case: string          // Descripción del caso de prueba
}
Output: {
  validated: boolean,
  related_specs: [{
    ticket_id: string,
    url: string,
    excerpt: string
  }],
  gaps: string[]             // Aspectos del test case sin cobertura en specs
}
```

### 3.5 `generate_document`

Dispara la generación asincrónica de un documento estructurado.

```typescript
Tool: generate_document
Input: {
  project_id: string,
  type: "functional_spec" | "meeting_summary" | "test_cases" | "module_overview",
  context_query: string,     // Qué debe cubrir el documento
  format: "docx" | "pdf"
}
Output: {
  job_id: string,
  status_url: string,        // Para polling del estado
  estimated_seconds: number  // Estimación de tiempo de generación
}
```

### 3.6 `get_document_status`

Consulta el estado de un job de generación de documento.

```typescript
Tool: get_document_status
Input: {
  job_id: string
}
Output: {
  status: "queued" | "processing" | "completed" | "failed",
  download_url?: string,     // Presente solo cuando status = completed
  error?: string             // Presente solo cuando status = failed
}
```

---

## 4. Autenticación

### 4.1 Personal Access Tokens (PAT)

El mecanismo de auth recomendado es PATs — tokens de larga duración emitidos por la plataforma, con scopes definidos, revocables desde la UI.

```
Developer crea PAT en Knowledge Platform UI
  → selecciona proyectos accesibles y permisos
  → copia el token (se muestra una sola vez)
  → lo configura en su cliente MCP

knowledge-mcp valida el PAT contra la Knowledge Platform
  → intercambia PAT por JWT de corta duración para llamadas internas
  → cachea el JWT en memoria (TTL: duración del JWT)
```

### 4.2 Scopes de PAT

| Scope | Permite |
|-------|---------|
| `knowledge:read` | search_knowledge, get_project_context, list_projects |
| `knowledge:validate` | validate_test_case |
| `knowledge:generate` | generate_document, get_document_status |
| `knowledge:admin` | Todos los anteriores + gestión de fuentes |

### 4.3 Configuración en clientes

**Claude Code** (`.claude/settings.json`):
```json
{
  "mcpServers": {
    "mobeats-knowledge": {
      "command": "npx",
      "args": ["-y", "@mobeats/knowledge-mcp"],
      "env": {
        "KNOWLEDGE_API_URL": "https://api.knowledge.mobeats.com.ar",
        "KNOWLEDGE_PAT": "mbk_pat_xxxxxxxxxxxx"
      }
    }
  }
}
```

**Claude Desktop** (`claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "mobeats-knowledge": {
      "command": "npx",
      "args": ["-y", "@mobeats/knowledge-mcp"],
      "env": {
        "KNOWLEDGE_API_URL": "https://api.knowledge.mobeats.com.ar",
        "KNOWLEDGE_PAT": "mbk_pat_xxxxxxxxxxxx"
      }
    }
  }
}
```

---

## 5. Implementación Técnica

### 5.1 Stack

- **Runtime**: Node.js (TypeScript) — ecosistema MCP más maduro, SDKs oficiales disponibles
- **MCP SDK**: `@modelcontextprotocol/sdk`
- **Transport**: stdio (local) + SSE (remoto)
- **Distribución**: npm package público `@mobeats/knowledge-mcp`

### 5.2 Estructura del repositorio

```
knowledge-mcp/
├── src/
│   ├── index.ts          ← entry point, MCP server setup
│   ├── tools/
│   │   ├── search.ts
│   │   ├── context.ts
│   │   ├── validate.ts
│   │   ├── generate.ts
│   │   └── projects.ts
│   ├── auth/
│   │   ├── pat.ts        ← PAT validation + JWT exchange
│   │   └── cache.ts      ← JWT cache con TTL
│   └── client/
│       └── api.ts        ← HTTP client para Knowledge Platform API
├── package.json
└── README.md
```

### 5.3 Principios de implementación

- **Stateless**: el server no almacena estado entre tool calls
- **Thin adapter**: ninguna lógica de negocio propia — todo se delega a la API
- **Error handling**: errores de la API se traducen a MCP errors con mensajes claros para el LLM
- **RBAC transparente**: los permisos los maneja la API — el MCP server no duplica lógica de permisos

---

## 6. RBAC y Seguridad

- El MCP server actúa en nombre del usuario autenticado via PAT
- No tiene acceso a proyectos que el usuario no pueda ver
- Los JWTs intercambiados internamente tienen vida corta (15 min)
- Los PATs son revocables desde la UI de la Knowledge Platform sin necesidad de reconfiguracion del cliente
- Los PATs se almacenan hasheados (bcrypt) en la base de datos — nunca en texto plano
- Rate limiting: el MCP server hereda los rate limits de la API subyacente

---

## 7. Casos de Uso Principales

### Developer trabajando en una feature

```
"¿Cómo está implementado el flujo de re-ingesta según las specs?"
→ search_knowledge(query, project_id)
→ Claude responde con contexto + fuentes citadas
```

### QA validando un caso de prueba

```
"Validá este test case: 'Dado un usuario Viewer, cuando intenta 
 generar un documento, entonces recibe 403'"
→ validate_test_case(project_id, test_case)
→ retorna specs relacionadas y gaps detectados
```

### PM consultando historial de decisiones

```
"¿Qué decidimos sobre el modelo de datos para multi-tenancy?"
→ search_knowledge(query, project_id, { source_type: ["openproject"] })
→ decisiones ordenadas por fecha con links a tickets
```

### Onboarding de nuevo integrante

```
"Dame el contexto general del proyecto X"
→ get_project_context(project_id)
→ resumen ejecutivo + fuentes activas + decisiones recientes
```

---

## 8. Criterios de Aceptación

- [ ] `search_knowledge` retorna respuesta con fuentes citadas en < 3s (P95)
- [ ] `list_projects` solo retorna proyectos accesibles para el PAT autenticado
- [ ] Un PAT revocado deja de funcionar en menos de 60 segundos
- [ ] El server funciona como stdio transport (Claude Code local)
- [ ] El server funciona como SSE transport (integración remota)
- [ ] Publicado como `@mobeats/knowledge-mcp` en npm
- [ ] README con instrucciones de configuración para Claude Code y Claude Desktop
- [ ] Tests unitarios de cada tool con mocks de la API

---

## 9. Lo que está fuera de scope (v1)

- UI de gestión de PATs (se puede hacer desde la API directamente en v1)
- MCP Resources (solo Tools en v1 — Resources se agregan en v2)
- Streaming de respuestas largas
- Soporte para otros transportes (HTTP+SSE server-side para múltiples clientes simultáneos)
- Rate limiting propio en el MCP server (lo maneja la API subyacente)

---

## 10. Dependencias y Orden de Implementación

Este RFC depende de:
- **Fase 1 completa**: API REST operativa, RAG funcionando, RBAC implementado
- **Fase 2 completa**: retrieval híbrido funcionando (mejora la calidad de `search_knowledge`)
- **PAT management**: endpoint `POST /api/v1/auth/pats` y `DELETE /api/v1/auth/pats/{id}` en la API

Estimación: **2 semanas** una vez que las dependencias están resueltas.
