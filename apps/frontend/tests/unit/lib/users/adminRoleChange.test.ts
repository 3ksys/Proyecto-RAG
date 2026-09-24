/**
 * adminRoleChange.test.ts — Strict TDD (RED first).
 *
 * El texto del paso de confirmación de `EditUserModal` al cambiar el tipo de
 * sujeto (`frontend-app-shell §el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`).
 * Es una función pura para que las tres variantes se verifiquen sin montar el
 * modal: promover, quitarle el rol a otro y quitárselo a uno mismo.
 *
 * Lo que tiene que decir cada una (design D6, nota N2): el degradado queda sin
 * Área ni Nivel, y el gate de acceso del frontend (`setSession`) deniega a un
 * sujeto sin áreas con `no_access_grants`. O sea que NO entra a la aplicación
 * hasta que le asignen Área y Nivel — un texto que dijera "queda como Sin
 * asignar" sin eso prometería un acceso que no existe.
 */

import { describe, it, expect } from "vitest";
import { adminRoleChangeText } from "@/lib/users/adminRoleChange";
import type { AdminRoleChangeText } from "@/lib/users/adminRoleChange";

function flatten(text: AdminRoleChangeText): string {
  return [text.title, ...text.consequences, text.confirmLabel].join(" ");
}

describe("adminRoleChangeText", () => {
  it("test_admin_role_change_text_differs_for_promote_demote_and_self_demote", () => {
    const promote = flatten(adminRoleChangeText({ makeAdmin: true, isSelf: false }));
    const demote = flatten(adminRoleChangeText({ makeAdmin: false, isSelf: false }));
    const selfDemote = flatten(adminRoleChangeText({ makeAdmin: false, isSelf: true }));

    // Los tres difieren.
    expect(new Set([promote, demote, selfDemote]).size).toBe(3);

    // Promover: lo que se pierde, nombrado.
    expect(promote).toMatch(/Área/);
    expect(promote).toMatch(/Nivel/);
    expect(promote).toMatch(/permisos de plataforma/i);
    expect(promote).toMatch(/compartir/i);
    expect(promote).toMatch(/se cierra su sesión/i);

    // Solo el último habla de la sesión PROPIA.
    expect(selfDemote).toMatch(/tu sesión/i);
    expect(promote).not.toMatch(/tu sesión/i);
    expect(demote).not.toMatch(/tu sesión/i);
    expect(demote).toMatch(/se cierra su sesión/i);

    // Los dos de quitar el rol dicen que no se entra hasta tener Área y Nivel (N2).
    for (const text of [demote, selfDemote]) {
      expect(text).toMatch(/no va(s)? a poder (volver a )?entrar/i);
      expect(text).toMatch(/Área y Nivel/);
    }
    // Y promover NO lo dice: el promovido entra como Admin en su login siguiente.
    expect(promote).not.toMatch(/poder (volver a )?entrar/i);
  });

  it("test_admin_role_change_text_self_flag_only_matters_when_removing_the_role", () => {
    // Un Admin que abre su propia fila es Admin, así que "promoverse" no es un
    // estado alcanzable; si llegara, el texto correcto es el de promover y
    // nunca uno que anuncie el cierre de la sesión propia.
    expect(adminRoleChangeText({ makeAdmin: true, isSelf: true })).toEqual(
      adminRoleChangeText({ makeAdmin: true, isSelf: false })
    );
    expect(adminRoleChangeText({ makeAdmin: false, isSelf: true })).not.toEqual(
      adminRoleChangeText({ makeAdmin: false, isSelf: false })
    );
  });
});
