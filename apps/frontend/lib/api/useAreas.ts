/**
 * useAreas.ts — TanStack Query hook para `GET /areas`.
 *
 * El catálogo ASIGNABLE: las Áreas de la organización con sus Niveles y sus
 * Sub-áreas, que es lo que los tres selectores del sujeto necesitan, en UN
 * request (los tres están encadenados: el Nivel elegible depende del Área, y la
 * Sub-área también).
 *
 * POR QUÉ ESTE HOOK Y NO DERIVAR EL CATÁLOGO DE `useUsers`
 * ---------------------------------------------------------
 * Es la trampa de derivación de esta unidad, y las dos formas se ven iguales:
 * las opciones de FILTRO se derivan de las filas cargadas y está bien —sólo se
 * puede filtrar lo que se cargó—, pero derivar las ASIGNABLES de la misma lista
 * dejaría a la **primera persona de un Área sin poder ser creada nunca** y a un
 * Área recién creada **invisible**.
 *
 * DEVUELVE EL CATÁLOGO TAL CUAL
 * ------------------------------
 * Ni reordenado —el `ORDER BY` del servidor ya lo hizo—, ni con los tres
 * Niveles completados, ni con las Áreas sin Niveles filtradas. El backend
 * devuelve lo que HAY: un hook que completara el catálogo produciría un
 * `level_id` inexistente, y uno que filtrara un Área sin Niveles la volvería
 * invisible sin decir por qué no se puede asignar.
 *
 * EL 403 ES UN CASO REAL Y DECLARADO
 * -----------------------------------
 * `GET /areas` está gateado con `asignar_area_subarea_nivel` y `POST /users`
 * con `crear_editar_desactivar_usuarios`: son claves DISTINTAS. Un
 * administrador con la gestión de usuarios y sin la de asignación puede MANDAR
 * un sujeto en el alta y no puede LEER el catálogo para elegirlo. El error se
 * relaya y la pantalla lo dice explícitamente en vez de mostrar tres selectores
 * vacíos, que se leerían como "no hay Áreas".
 *
 * `staleTime` largo: el catálogo de Áreas cambia con una decisión
 * organizacional, no con cada alta. Refrescarlo cada minuto —como la lista de
 * usuarios— gastaría requests para ver el mismo organigrama.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { Area, ListAreasResponse } from "@/types/api";

export function useAreas() {
  return useQuery<Area[], Error>({
    queryKey: ["areas"],
    queryFn: async () => {
      const response = await apiClient<ListAreasResponse>("/areas");
      return response.areas;
    },
    staleTime: 5 * 60 * 1000,
  });
}
