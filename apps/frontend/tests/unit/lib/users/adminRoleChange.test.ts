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
import type { AdminRoleChangeInput, AdminRoleChangeText } from "@/lib/users/adminRoleChange";

function flatten(text: AdminRoleChangeText): string {
  return [text.title, ...text.consequences, text.confirmLabel].join(" ");
}

/** Un Miembro activo con Área y Nivel: el caso en el que promover SÍ quita cosas. */
const ACTIVE_MEMBER = { targetStatus: "active", targetHasLevel: true } as const;

function textFor(input: Partial<AdminRoleChangeInput>): string {
  return flatten(adminRoleChangeText({ makeAdmin: true, isSelf: false, ...ACTIVE_MEMBER, ...input }));
}

describe("adminRoleChangeText", () => {
  it("test_admin_role_change_text_differs_for_promote_demote_and_self_demote", () => {
    const promote = textFor({ makeAdmin: true });
    const demote = textFor({ makeAdmin: false });
    const selfDemote = textFor({ makeAdmin: false, isSelf: true });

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
    expect(textFor({ makeAdmin: true, isSelf: true })).toEqual(textFor({ makeAdmin: true }));
    expect(textFor({ makeAdmin: false, isSelf: true })).not.toEqual(textFor({ makeAdmin: false }));
  });

  // READABILITY-004 del 4R: el texto de promover afirmaba pérdidas y un cierre
  // de sesión para CUALQUIER objetivo. Depende del objetivo: qué tiene para
  // perder (Nivel) y si puede tener una sesión abierta (`status`).

  it("test_admin_role_change_text_promote_unassigned_names_no_losses_and_a_conditional_session_close", () => {
    const text = textFor({ targetStatus: "active", targetHasLevel: false });

    expect(text).toMatch(/no pierde ninguna asignación/i);
    expect(text).not.toMatch(/pierde su Área/i);
    expect(text).not.toMatch(/permisos de plataforma/i);
    expect(text).not.toMatch(/destinatario/i);
    // Un usuario Sin asignar no entra a la aplicación (`no_access_grants`), así
    // que puede no tener sesión: el texto no afirma que se cierra una.
    expect(text).toMatch(/si tiene una sesión abierta, se cierra/i);
    expect(text).toMatch(/Gana toda la administración/);
  });

  it("test_admin_role_change_text_promote_pending_says_there_is_no_session_to_close", () => {
    const unassigned = textFor({ targetStatus: "pending", targetHasLevel: false });
    const withLevel = textFor({ targetStatus: "pending", targetHasLevel: true });

    for (const text of [unassigned, withLevel]) {
      expect(text).toMatch(/nunca inició sesión/i);
      expect(text).not.toMatch(/se cierra/i);
    }
    // Un pending con Nivel sí pierde su asignación, aunque no tenga sesión.
    expect(withLevel).toMatch(/pierde su Área, Sub-área y Nivel/i);
    expect(unassigned).toMatch(/no pierde ninguna asignación/i);
  });

  it("test_admin_role_change_text_promote_member_with_level_names_every_loss_and_closes_the_session", () => {
    const text = textFor({ targetStatus: "active", targetHasLevel: true });

    expect(text).toMatch(/pierde su Área, Sub-área y Nivel/i);
    expect(text).toMatch(/permisos de plataforma/i);
    expect(text).toMatch(/destinatario/i);
    expect(text).toMatch(/se cierra su sesión: va a tener que volver a iniciarla/i);
    expect(text).not.toMatch(/si tiene una sesión/i);
  });

  it("test_admin_role_change_text_demote_pending_admin_says_there_is_no_session_to_close", () => {
    // La misma falsedad existía al quitarle el rol a un Admin `pending` (el del
    // bootstrap que nunca entró): "Se cierra su sesión" sin sesión que cerrar.
    const text = textFor({ makeAdmin: false, targetStatus: "pending", targetHasLevel: false });

    expect(text).toMatch(/nunca inició sesión/i);
    expect(text).not.toMatch(/se cierra/i);
    expect(text).toMatch(/Área y Nivel/);
  });
});
