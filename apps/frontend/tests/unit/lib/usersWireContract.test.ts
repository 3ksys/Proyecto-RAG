/**
 * usersWireContract.test.ts — Strict TDD (RED first).
 *
 * PR3b. El guard que existe por una lección medida, no por prudencia.
 *
 * POR QUÉ ESTE ARCHIVO EXISTE
 * ----------------------------
 * `tests/unit/lib/api/useUsers.test.ts` era VERDE contra un payload que
 * producción ya no manda: construía a mano `{ role: "org_admin", grants: [...] }`,
 * la forma de cable de ANTES de PR2b, así que probaba que el mapper copia un
 * campo que el backend dejó de emitir. Pasaba por una razón distinta a su
 * nombre.
 *
 * **Un fixture escrito a mano no caduca cuando cambia el contrato.** Tiparlo
 * contra `types/api.ts` ayuda —el typecheck es un gate— pero no alcanza:
 * `types/api.ts` también se mantiene a mano, así que los dos pueden quedar
 * rancios JUNTOS y el typecheck seguiría verde. Lo único que se rompe cuando el
 * contrato REAL cambia es comparar contra la fuente: los modelos Pydantic.
 *
 * Es el mismo instrumento que este repo ya usa para otros invariantes que
 * ningún typecheck ve (`token-ledger.test.ts`, `no-light-mode-tokens.test.ts`
 * leen archivos y aseveran sobre su contenido).
 *
 * LO QUE ESTE TEST **NO** VERIFICA, dicho explícitamente
 * ------------------------------------------------------
 * Compara **nombres de campo**, no tipos: `level_number: int` contra
 * `level_number: number | null` es coincidencia de nombre y nada más. Un cambio
 * de tipo sin cambio de nombre pasa. Eso es deliberado —parsear el sistema de
 * tipos de Pydantic desde TypeScript sería un generador de OpenAPI mal hecho— y
 * la clase de defecto que costó el 422 fue exactamente de NOMBRES: `role` y
 * `grants` desaparecieron y `subject` apareció.
 */

import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const BACKEND_SCHEMAS = resolve(__dirname, "../../../../backend/src/mobeats_kb/api/schemas");
const FRONTEND_TYPES = resolve(__dirname, "../../../types/api.ts");

/**
 * Quitar los docstrings ANTES de buscar campos anotados.
 *
 * Sin esto, una línea de prosa indentada que casualmente tenga la forma
 * `palabra: Tipo` se contaría como campo, y el test declararía deuda que no
 * existe — el mismo falso positivo que el grep de nombres de test ya produjo
 * dos veces en este repo (un nombre de archivo y un fixture contados como
 * funciones).
 */
function stripDocstrings(source: string): string {
  const out: string[] = [];
  let inside = false;
  for (const line of source.split("\n")) {
    const fences = (line.match(/"""/g) ?? []).length;
    if (!inside) {
      if (fences === 1) inside = true;
      if (fences === 0) out.push(line);
      continue;
    }
    if (fences >= 1) inside = false;
  }
  return out.join("\n");
}

/** Los campos anotados del cuerpo de UNA clase Pydantic, en orden de aparición. */
function pydanticFields(moduleName: string, className: string): string[] {
  const source = stripDocstrings(readFileSync(resolve(BACKEND_SCHEMAS, moduleName), "utf8"));
  const lines = source.split("\n");
  const start = lines.findIndex((line) => line.startsWith(`class ${className}(`));
  expect(start, `no se encontró \`class ${className}\` en ${moduleName}`).toBeGreaterThan(-1);

  const fields: string[] = [];
  for (const line of lines.slice(start + 1)) {
    if (line.startsWith("class ")) break;
    const match = /^ {4}([a-z_][a-z0-9_]*): [A-Za-z[]/.exec(line);
    if (match && match[1] !== "model_config") fields.push(match[1]);
  }
  return fields;
}

/** Los campos declarados en el cuerpo de UNA interfaz de `types/api.ts`. */
function tsInterfaceFields(interfaceName: string): string[] {
  const source = readFileSync(FRONTEND_TYPES, "utf8");
  const lines = source.split("\n");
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

describe("el contrato de cable de /users y /areas está espejado en types/api.ts", () => {
  it("test_the_parser_is_not_vacuous: reconoce campos reales y descarta la prosa", () => {
    // Sin este control, un parser que devolviera `[]` para todo haría verdes a
    // TODOS los tests de abajo por comparar dos conjuntos vacíos. Es el mismo
    // control de no-vacuidad que el grep de nombres de test necesitó.
    const subject = pydanticFields("users.py", "UserSubjectOut");
    expect(subject.length).toBeGreaterThanOrEqual(8);
    expect(subject).toContain("is_admin");
    expect(subject).not.toContain("model_config");
    // Y ninguna palabra de prosa: `UserSubjectOut` tiene un docstring largo.
    expect(subject.every((name) => /^[a-z_][a-z0-9_]*$/.test(name))).toBe(true);

    expect(tsInterfaceFields("UserSubject").length).toBeGreaterThanOrEqual(8);
  });

  it.each([
    ["UserSubjectOut", "users.py", "UserSubject"],
    ["UserManagementItem", "users.py", "UserManagementRow"],
    ["CreateUserResponse", "users.py", "CreateUserResponse"],
    // usuarios-invitacion-y-borrado (5.1): el estado de invitación y las rutas
    // de ciclo de vida. Una forma que la UI LEE (listado, alta, reenvío) o
    // MANDA (desactivación) y que no se compara acá caduca en silencio.
    ["InvitationState", "users.py", "InvitationState"],
    ["ListUsersResponse", "users.py", "ListUsersResponse"],
    ["CreateUserInvitation", "users.py", "CreateUserInvitation"],
    ["ResendInvitationResponse", "users.py", "ResendInvitationResponse"],
    ["DeactivationRequest", "users.py", "DeactivationRequest"],
    ["UserDirectoryItem", "users.py", "UserDirectoryEntry"],
    ["AreaLevelOut", "areas.py", "AreaLevel"],
    ["AreaSubareaOut", "areas.py", "AreaSubarea"],
    ["AreaOut", "areas.py", "Area"],
  ])(
    "test_wire_contract_field_names_match: %s (%s) <-> %s",
    (pyClass, pyModule, tsInterface) => {
      expect(tsInterfaceFields(tsInterface).sort()).toEqual(
        pydanticFields(pyModule, pyClass).sort()
      );
    }
  );

  it("test_create_user_request_mirrors_the_mixin_plus_its_own_fields", () => {
    // `CreateUserRequest` HEREDA de `SubjectAssignmentMixin`, así que el
    // contrato de cable es la UNIÓN de los dos cuerpos. La herencia se declara
    // acá y no se infiere del archivo: inferirla sería reimplementar el MRO de
    // Python en un test.
    const expected = [
      ...pydanticFields("users.py", "SubjectAssignmentMixin"),
      ...pydanticFields("users.py", "CreateUserRequest"),
    ];
    expect(expected).toContain("area_id");
    expect(expected).toContain("first_name");
    expect(tsInterfaceFields("CreateUserRequest").sort()).toEqual(expected.sort());
  });

  it("test_the_retired_role_enum_is_gone_from_the_wire_types: `role` y `grants` salieron en PR2b", () => {
    // La aserción que habría atrapado el 422: los dos campos existían en
    // `types/api.ts` mucho después de que el backend dejara de emitirlos.
    expect(tsInterfaceFields("UserManagementRow")).not.toContain("role");
    expect(tsInterfaceFields("UserManagementRow")).not.toContain("grants");
    expect(readFileSync(FRONTEND_TYPES, "utf8")).not.toMatch(/export interface RoleGrant\b/);
  });
});
