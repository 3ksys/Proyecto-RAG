/**
 * adminRoleChange.ts — el texto del paso de confirmación al cambiar el tipo de
 * sujeto (`PUT /users/{user_id}/admin`).
 *
 * `frontend-app-shell §el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`,
 * design D6. Pura, para que las tres acciones —y sus variantes según el
 * objetivo, abajo— se verifiquen sin montar `EditUserModal`:
 *
 * | `makeAdmin` | `isSelf` | Variante |
 * |---|---|---|
 * | `true` | cualquiera | promover |
 * | `false` | `false` | quitarle el rol a otro |
 * | `false` | `true` | quitarse el rol a uno mismo |
 *
 * "Promoverse" no es alcanzable —quien abre su propia fila ya es Admin—, así
 * que `isSelf` solo distingue cuando se QUITA el rol.
 *
 * POR QUÉ LOS DOS DE QUITAR DICEN "NO VA A PODER ENTRAR" (nota N2)
 * ------------------------------------------------------------------
 * El degradado queda sin Área ni Nivel, y `authStore.setSession` deniega a un
 * sujeto sin áreas con `no_access_grants`
 * (`frontend-auth §el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto`).
 * Decir solo "queda Sin asignar" haría creer que entra con un menú mínimo.
 *
 * QUÉ SE PIERDE Y QUÉ SESIÓN SE CIERRA DEPENDEN DEL OBJETIVO (READABILITY-004)
 * ------------------------------------------------------------------------------
 * Todo cambio de tipo sube el piso de revocación del afectado (design D3), pero
 * eso solo cierra una sesión si hay una. Y promover solo quita algo si el
 * usuario tenía Nivel. Afirmarlo para cualquier objetivo era falso:
 *
 * | Objetivo | Pérdidas al promover | Sesión |
 * |---|---|---|
 * | `active` con Nivel | Área, Sub-área, Nivel, permisos de plataforma | se cierra |
 * | `active` Sin asignar | ninguna | "si tiene una abierta": sin áreas no entra (`no_access_grants`) |
 * | `pending` | las del Nivel, si lo tiene | nunca inició sesión: no hay nada que cerrar |
 *
 * La misma regla de sesión vale al quitarle el rol a otro: un Admin `pending`
 * (el del bootstrap que nunca entró) no tiene sesión. Quitarse el rol a uno
 * mismo siempre la cierra: quien lo hace está usando la aplicación.
 */

import type { UserStatus } from "@/types/users";

export interface AdminRoleChangeText {
  /** Encabezado del paso de confirmación. */
  title: string;
  /** Lo que pasa si se confirma, un punto por renglón. */
  consequences: string[];
  /** Rótulo del botón que confirma. */
  confirmLabel: string;
}

export interface AdminRoleChangeInput {
  /** El valor que se va a mandar: el OPUESTO al tipo actual del usuario abierto. */
  makeAdmin: boolean;
  /** El usuario abierto es quien está usando la aplicación. */
  isSelf: boolean;
  /** `status` del usuario abierto: un `pending` nunca inició sesión. */
  targetStatus: UserStatus;
  /** El usuario abierto tiene Nivel (y por lo tanto Área): es lo que promover le quita. */
  targetHasLevel: boolean;
}

const PROMOTE_LOSSES = [
  "Pierde su Área, Sub-área y Nivel.",
  "Pierde los permisos de plataforma de su Nivel y la capacidad de compartir conversaciones.",
  "Deja de figurar como destinatario al compartir.",
];

const PROMOTE_NO_LOSSES = "No pierde ninguna asignación: no tiene Área, Sub-área ni Nivel.";

const NO_SESSION = "Nunca inició sesión, así que no hay ninguna sesión que cerrar.";

function promoteSessionLine({ targetStatus, targetHasLevel }: AdminRoleChangeInput): string {
  if (targetStatus === "pending") return NO_SESSION;
  // Sin Nivel no tiene áreas, y el gate de acceso lo deja afuera: puede no
  // tener ninguna sesión abierta.
  if (!targetHasLevel) return "Si tiene una sesión abierta, se cierra: va a tener que volver a iniciarla.";
  return "Se cierra su sesión: va a tener que volver a iniciarla.";
}

function promote(input: AdminRoleChangeInput): AdminRoleChangeText {
  return {
    title: "¿Convertir en administrador?",
    consequences: [
      ...(input.targetHasLevel ? PROMOTE_LOSSES : [PROMOTE_NO_LOSSES]),
      "Gana toda la administración de la organización.",
      promoteSessionLine(input),
    ],
    confirmLabel: "Sí, convertir en administrador",
  };
}

function demoteOther({ targetStatus }: AdminRoleChangeInput): AdminRoleChangeText {
  return {
    title: "¿Quitar el rol de administrador?",
    consequences: [
      "Queda Sin asignar: sin Área, Sub-área ni Nivel.",
      "No va a poder entrar a la aplicación hasta que se le asigne Área y Nivel.",
      targetStatus === "pending" ? NO_SESSION : "Se cierra su sesión.",
    ],
    confirmLabel: "Sí, quitar el rol",
  };
}

const DEMOTE_SELF: AdminRoleChangeText = {
  title: "¿Quitarte el rol de administrador?",
  consequences: [
    "Se cierra tu sesión en cuanto confirmes.",
    "No vas a poder volver a entrar hasta que otro administrador te asigne Área y Nivel.",
    "No vas a volver a ver esta pantalla.",
  ],
  confirmLabel: "Sí, quitarme el rol",
};

export function adminRoleChangeText(input: AdminRoleChangeInput): AdminRoleChangeText {
  if (input.makeAdmin) return promote(input);
  return input.isSelf ? DEMOTE_SELF : demoteOther(input);
}
