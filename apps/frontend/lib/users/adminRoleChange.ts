/**
 * adminRoleChange.ts — el texto del paso de confirmación al cambiar el tipo de
 * sujeto (`PUT /users/{user_id}/admin`).
 *
 * `frontend-app-shell §el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`,
 * design D6. Pura, para que las tres variantes se verifiquen sin montar
 * `EditUserModal`:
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
 * Todo cambio de tipo, en cualquier sentido, sube el piso de revocación del
 * afectado (design D3): por eso las tres variantes anuncian el cierre de sesión.
 */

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
}

const PROMOTE: AdminRoleChangeText = {
  title: "¿Convertir en administrador?",
  consequences: [
    "Pierde su Área, Sub-área y Nivel.",
    "Pierde los permisos de plataforma de su Nivel y la capacidad de compartir conversaciones.",
    "Deja de figurar como destinatario al compartir.",
    "Gana toda la administración de la organización.",
    "Se cierra su sesión: va a tener que volver a iniciarla.",
  ],
  confirmLabel: "Convertir en administrador",
};

const DEMOTE_OTHER: AdminRoleChangeText = {
  title: "¿Quitar el rol de administrador?",
  consequences: [
    "Queda Sin asignar: sin Área, Sub-área ni Nivel.",
    "No va a poder entrar a la aplicación hasta que se le asigne Área y Nivel.",
    "Se cierra su sesión.",
  ],
  confirmLabel: "Quitar rol de administrador",
};

const DEMOTE_SELF: AdminRoleChangeText = {
  title: "¿Quitarte el rol de administrador?",
  consequences: [
    "Se cierra tu sesión en cuanto confirmes.",
    "No vas a poder volver a entrar hasta que otro administrador te asigne Área y Nivel.",
    "No vas a volver a ver esta pantalla.",
  ],
  confirmLabel: "Quitarme el rol",
};

export function adminRoleChangeText({ makeAdmin, isSelf }: AdminRoleChangeInput): AdminRoleChangeText {
  if (makeAdmin) return PROMOTE;
  return isSelf ? DEMOTE_SELF : DEMOTE_OTHER;
}
