/**
 * driveSyncEventsWireContract.test.ts — Strict TDD.
 *
 * drive-sync-event-log, unidades 1.6 y 1.7. Es el **pie 3** del requirement
 * `vocabulario-cerrado-de-eventos-verificado-en-tres-capas`, y el único de los
 * cuatro que **mira la fuente**.
 *
 * POR QUÉ ESTE ARCHIVO EXISTE
 * ----------------------------
 * `Record<DriveSyncEventCode, string>` (pie 4, `lib/driveSyncEventCopy.ts`)
 * protege **una** mitad: que ningún valor ya presente en la unión TS quede sin
 * copy. No protege la mitad que ya falló en este repo: que un código agregado
 * **en Python** llegue a la unión. `types/api.ts` se mantiene **a mano** —lo
 * dice su propio encabezado— así que los dos lados pueden quedar rancios
 * JUNTOS y el typecheck seguiría verde. Lo único que se rompe cuando la fuente
 * cambia es comparar contra la fuente.
 *
 * Mismo instrumento que `usersWireContract.test.ts`, que es el único mecanismo
 * del repo que cruza el límite de lenguaje: `readFileSync` del módulo Python y
 * aserción sobre su contenido. `token-ledger.test.ts` y
 * `no-light-mode-tokens.test.ts` usan la misma forma para invariantes que ningún
 * typecheck ve.
 *
 * LO QUE ESTE TEST **NO** VERIFICA, dicho explícitamente
 * ------------------------------------------------------
 * Compara **el conjunto de códigos**, no severidades ni claves de payload: esas
 * dos no cruzan el cable todavía (la severidad viaja como campo de cada fila, no
 * como mapa). Tampoco compara el ORDEN, porque un reordenamiento de familias no
 * rompe ningún consumidor y convertirlo en rojo sería ruido. Lo que sí es
 * normativo es la **igualdad exacta de conjuntos**: sin sobrantes de ningún lado.
 */

import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const PYTHON_VOCABULARY = resolve(
  __dirname,
  "../../../../backend/src/mobeats_kb/application/services/drive_sync_events.py"
);
const FRONTEND_TYPES = resolve(__dirname, "../../../types/api.ts");
const PYTHON_WIRE_SCHEMAS = resolve(
  __dirname,
  "../../../../backend/src/mobeats_kb/api/schemas/drive_sync_events.py"
);

/** Leer normalizando CRLF: este repo mezcla finales de línea POR ARCHIVO. */
function read(path: string): string {
  return readFileSync(path, "utf8").replace(/\r\n/g, "\n");
}

/**
 * Los códigos de la tupla `EVENT_CODES`, y **sólo** los de la tupla.
 *
 * El recorte al bloque de la tupla es lo que hace al parser no vacuo por el otro
 * lado: `EVENT_SEVERITY` y `EVENT_PAYLOAD_KEYS` repiten los 25 identificadores
 * como claves, y el docstring del módulo los menciona en prosa. Un parser que
 * levantara todo string entre comillas del archivo devolvería el conjunto
 * correcto **por coincidencia** y seguiría devolviéndolo aunque la tupla
 * estuviera vacía — o sea, pasaría con la implementación correcta y con la
 * incorrecta, que es la forma exacta de los tres tests vacuos que este repo ya
 * encontró.
 *
 * Toma la fuente como argumento (y no la lee adentro) justamente para que el
 * test de no-vacuidad pueda alimentarlo con un fragmento fabricado.
 */
export function eventCodesFrom(source: string): string[] {
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const start = lines.findIndex((line) => line.startsWith("EVENT_CODES: tuple[str, ...] = ("));
  expect(start, "no se encontró la tupla `EVENT_CODES` en el módulo Python").toBeGreaterThan(-1);

  const codes: string[] = [];
  for (const line of lines.slice(start + 1)) {
    if (line.startsWith(")")) break;
    const match = /^ {4}"([a-z][a-z0-9_]*)",$/.exec(line);
    if (match) codes.push(match[1]);
  }
  return codes;
}

/**
 * Las palabras entrecomilladas de un fragmento de una sola línea.
 *
 * `match(/…/g)` y no `matchAll`: el `target` de este tsconfig no permite iterar
 * el `RegExpStringIterator` que devuelve `matchAll` sin `--downlevelIteration`, y
 * `npm run typecheck` es gate.
 */
function quotedWords(fragment: string): string[] {
  return (fragment.match(/"[a-z]+"/g) ?? []).map((hit) => hit.slice(1, -1));
}

/** Los miembros de una unión literal de `types/api.ts`, en orden de aparición. */
export function unionMembersFrom(source: string, unionName: string): string[] {
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const start = lines.findIndex((line) => line.startsWith(`export type ${unionName} =`));
  expect(start, `no se encontró \`export type ${unionName}\``).toBeGreaterThan(-1);

  const members: string[] = [];
  for (const line of lines.slice(start + 1)) {
    const match = /^ {2}\| "([a-z][a-z0-9_]*)";?$/.exec(line);
    if (!match) break;
    members.push(match[1]);
  }
  return members;
}

describe("el vocabulario de eventos de sync de Drive es el mismo en Python y en TypeScript", () => {
  it("test_drive_sync_event_contract_parser_is_not_vacuous", () => {
    // Espeja `test_the_parser_is_not_vacuous` de usersWireContract.test.ts. Sin
    // este control, un parser que devolviera `[]` para todo haría verde al test
    // de abajo comparando dos conjuntos vacíos.
    //
    // El fragmento fabricado es el caso que importa: PROSA que menciona códigos
    // reales, y DOS MAPAS que los repiten como claves. Sólo los cuatro de la
    // tupla deben salir.
    const fragment = [
      '"""Prosa que menciona discovered_initial y "too_large" para tentarlo.',
      "",
      'El docstring habla de "access_lost" entre comillas, que es el caso peor.',
      '"""',
      "",
      "EVENT_CODES: tuple[str, ...] = (",
      "    # Descubrimiento",
      '    "discovered_initial",',
      '    "unattributed",',
      "    # Chunks",
      '    "chunks_archived",',
      '    "chunks_purged",',
      ")",
      "",
      "EVENT_SEVERITY: dict[str, Severity] = {",
      '    "access_lost": "error",',
      '    "too_large": "error",',
      "}",
      "",
      "EVENT_PAYLOAD_KEYS: dict[str, frozenset[str]] = {",
      '    "fetch_failed": frozenset(),',
      "}",
      "",
    ].join("\n");

    expect(eventCodesFrom(fragment)).toEqual([
      "discovered_initial",
      "unattributed",
      "chunks_archived",
      "chunks_purged",
    ]);

    // Y sobre los archivos REALES: reconoce códigos de verdad y nada de prosa.
    const codes = eventCodesFrom(read(PYTHON_VOCABULARY));
    expect(codes.length).toBeGreaterThanOrEqual(20);
    expect(codes).toContain("unattributed");
    expect(codes.every((code) => /^[a-z][a-z0-9_]*$/.test(code))).toBe(true);
    expect(new Set(codes).size).toBe(codes.length);

    const members = unionMembersFrom(read(FRONTEND_TYPES), "DriveSyncEventCode");
    expect(members.length).toBeGreaterThanOrEqual(20);
    expect(members).toContain("unattributed");
  });

  it("test_drive_sync_event_codes_match_the_python_vocabulary_exactly", () => {
    // Igualdad EXACTA de conjuntos: agregar un código sólo en Python pone esto
    // en rojo, y una unión TS con un código que Python ya no tiene también.
    const python = eventCodesFrom(read(PYTHON_VOCABULARY));
    const typescript = unionMembersFrom(read(FRONTEND_TYPES), "DriveSyncEventCode");

    expect([...typescript].sort()).toEqual([...python].sort());
  });

  it("test_drive_sync_event_severity_union_matches_the_python_literal", () => {
    // La severidad es un conjunto cerrado chico y viaja en cada fila. Se compara
    // contra el `Literal` de Python por la misma razón que los códigos: el lado
    // TS está escrito a mano.
    const source = read(PYTHON_VOCABULARY);
    const match = /^Severity = Literal\[(.+)\]$/m.exec(source);
    expect(match, "no se encontró el `Literal` de `Severity` en el módulo Python").not.toBeNull();

    const python = quotedWords(match?.[1] ?? "");
    expect(python.length).toBeGreaterThan(0);

    const typescript = read(FRONTEND_TYPES)
      .split("\n")
      .find((line) => line.startsWith("export type DriveSyncEventSeverity ="));
    expect(typescript, "no se encontró `export type DriveSyncEventSeverity`").toBeDefined();

    const members = quotedWords(typescript ?? "");
    expect(members.sort()).toEqual([...python].sort());
  });
});

/**
 * Los campos anotados del cuerpo de UNA clase Pydantic, sin docstrings.
 *
 * Mismo instrumento que `usersWireContract.test.ts`: quitar los docstrings
 * ANTES de buscar `nombre: Tipo`, porque una línea de prosa indentada con esa
 * forma se contaría como campo.
 */
export function pydanticFieldsFrom(source: string, className: string): string[] {
  const kept: string[] = [];
  let inside = false;
  for (const line of source.replace(/\r\n/g, "\n").split("\n")) {
    const fences = (line.match(/"""/g) ?? []).length;
    if (!inside) {
      if (fences === 1) inside = true;
      if (fences === 0) kept.push(line);
      continue;
    }
    if (fences >= 1) inside = false;
  }
  const start = kept.findIndex((line) => line.startsWith(`class ${className}(`));
  expect(start, `no se encontró \`class ${className}\``).toBeGreaterThan(-1);

  const fields: string[] = [];
  for (const line of kept.slice(start + 1)) {
    if (line.startsWith("class ")) break;
    const match = /^ {4}([a-z_][a-z0-9_]*): [A-Za-z[]/.exec(line);
    if (match && match[1] !== "model_config") fields.push(match[1]);
  }
  return fields;
}

/** Los campos declarados en el cuerpo de UNA interfaz de `types/api.ts`. */
export function tsInterfaceFieldsFrom(source: string, interfaceName: string): string[] {
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const start = lines.findIndex((line) => line.startsWith(`export interface ${interfaceName} {`));
  expect(start, `no se encontró \`export interface ${interfaceName}\``).toBeGreaterThan(-1);

  const fields: string[] = [];
  for (const line of lines.slice(start + 1)) {
    if (line.startsWith("}")) break;
    const match = /^ {2}([a-z_][a-z0-9_]*)\??: /.exec(line);
    if (match) fields.push(match[1]);
  }
  return fields;
}

describe("run_health cruza el cable con los mismos campos en Python y en TypeScript", () => {
  it("test_drive_sync_run_health_fields_match_the_python_schema", () => {
    const python = read(PYTHON_WIRE_SCHEMAS);
    const typescript = read(FRONTEND_TYPES);

    const pythonEntry = pydanticFieldsFrom(python, "DriveSyncRunHealthOut");
    // Anclaje anti-vacuidad: dos listas vacías serían iguales.
    expect(pythonEntry).toContain("alerting");
    expect(pythonEntry).toContain("last_run_id");
    // Corrección RESILIENCE-001: el cursor retenido y la causa de cada aviso.
    expect(pythonEntry).toContain("held_runs");
    expect(pythonEntry).toContain("cursor_held_since");
    expect(pythonEntry).toContain("held_alerting");
    expect(pythonEntry).toContain("failures_alerting");
    expect([...tsInterfaceFieldsFrom(typescript, "DriveSyncRunHealth")].sort()).toEqual(
      [...pythonEntry].sort()
    );

    // Y la página la lleva de los dos lados: un campo espejado que nadie
    // declara en la respuesta es un tipo que ningún dato llena.
    const pythonPage = pydanticFieldsFrom(python, "DriveSyncEventPageResponse");
    expect(pythonPage).toContain("run_health");
    expect([...tsInterfaceFieldsFrom(typescript, "DriveSyncEventPage")].sort()).toEqual(
      [...pythonPage].sort()
    );
  });
});
