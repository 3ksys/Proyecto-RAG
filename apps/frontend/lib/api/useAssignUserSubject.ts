/**
 * useAssignUserSubject.ts — TanStack Query mutation hook para `PATCH /users/{user_id}`.
 *
 * El ÚNICO endpoint que asigna, cambia o **retira** el sujeto de una fila que
 * YA existe. `POST /users` sólo crea filas nuevas, así que sin esta ruta "sin
 * sujeto" es un estado del que no se sale — y es el estado NORMAL de un alta
 * self-service.
 *
 * EL CUERPO VIAJA TAL CUAL, SIN LIMPIAR NI COMPLETAR NADA
 * ---------------------------------------------------------
 * `{area_id: null, subarea_id: null, level_id: null}` retira el sujeto: es la
 * rama "o ninguno" del par, y hace falta para revertir una asignación
 * equivocada. Un hook que "limpiara" los `null` mandaría un cuerpo distinto
 * del que el llamante armó — `toSubjectPayload` (`lib/users/memberSubjectDraft.ts`)
 * es el único traductor del borrador del formulario a esta forma; este hook no
 * repite esa traducción, sólo transporta lo que recibe.
 *
 * El id va en la RUTA, nunca en el cuerpo: `PATCH /users/{id}` declara
 * `extra="forbid"`, así que duplicarlo en el cuerpo sería 422.
 *
 * Gatea con `asignar_area_subarea_nivel`, distinto del permiso del alta
 * (`crear_editar_desactivar_usuarios`): un administrador puede crear usuarios
 * y no poder asignarles acceso, y un 403 se relaya tal cual.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { AssignUserSubjectRequest, UserManagementRow } from "@/types/api";

export interface AssignUserSubjectVariables {
  userId: string;
  subject: AssignUserSubjectRequest;
}

export function useAssignUserSubject() {
  const queryClient = useQueryClient();

  return useMutation<UserManagementRow, Error, AssignUserSubjectVariables>({
    mutationFn: ({ userId, subject }) =>
      apiClient<UserManagementRow>(`/users/${userId}`, {
        method: "PATCH",
        body: JSON.stringify(subject),
      }),
    onSuccess: () => {
      // Sin esto la fila sigue mostrando "Sin asignar" después de asignar, y
      // el administrador no tiene forma de saber si funcionó.
      queryClient.invalidateQueries({ queryKey: ["users"] });
    },
  });
}
