/**
 * RolesList.tsx — Organism: la pantalla de lista de Roles y permisos por Área
 * (PR6-B-FE, unidad B-FE.1, Figma frame `943:23078`).
 *
 * Consume `useAreas()` — el MISMO catálogo que `AreasList.tsx` — porque una
 * fila de esta lista sólo necesita el `id` y el `name` de cada Área para
 * armar su link de detalle (`/roles-permissions/area/{areaId}`); ninguna
 * sensibilidad ni permiso viaja acá.
 *
 * Banner "¿Necesitás dar de alta una nueva área? Hacelo desde Áreas": el alta
 * de Áreas vive en `/areas` (PR6-A-FE), no en esta pantalla — evita
 * duplicar el flujo de creación en dos lugares.
 *
 * "⚙ Configuración Admin" abre `/roles-permissions/admin` (B-FE.4, UC-R2b):
 * el sujeto Admin no es una fila de esta tabla (no es un Área), así que su
 * configuración es una pantalla separada, no una fila más.
 *
 * `app/(app)/roles-permissions/page.tsx` es sólo el shell de ruta; toda la
 * composición vive acá — mismo patrón que `AreasList.tsx`.
 */

"use client";

import Link from "next/link";
import { Settings } from "lucide-react";
import { useAreas } from "@/lib/api/useAreas";
import { Spinner } from "@/components/atoms/Spinner";

export function RolesList() {
  const { data: areas, isLoading, isError } = useAreas();

  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-medium text-foreground">Roles y permisos</h1>
          <p className="text-base text-foreground">
            Visualiza y administra el acceso de cada Área
          </p>
        </div>
        <Link
          href="/roles-permissions/admin"
          className="flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-accent-foreground"
        >
          <Settings className="size-5" aria-hidden="true" />
          Configuración Admin
        </Link>
      </div>

      <div className="rounded-md border border-border bg-card p-4 text-sm text-card-foreground">
        ¿Necesitás dar de alta una nueva área? Hacelo desde{" "}
        <Link href="/areas" className="font-medium text-foreground hover:underline">
          Áreas
        </Link>
        .
      </div>

      {isLoading && (
        <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
          <Spinner label="Cargando áreas..." />
          <span className="text-xs text-muted-foreground">Cargando…</span>
        </div>
      )}

      {!isLoading && isError && (
        <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
          No pudimos cargar las áreas. Intentá de nuevo más tarde.
        </p>
      )}

      {!isLoading && !isError && (
        <ul className="flex flex-col gap-2">
          {(areas ?? []).map((area) => (
            <li
              key={area.id}
              data-testid="roles-list-row"
              className="flex items-center justify-between rounded-lg border border-border bg-card p-4 text-sm text-card-foreground"
            >
              <span className="font-medium text-foreground">{area.name}</span>
              <Link
                href={`/roles-permissions/area/${area.id}`}
                className="rounded-md border border-input px-3 py-1.5 text-xs font-medium text-foreground hover:bg-muted"
              >
                {`Configurar ${area.name}`}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
