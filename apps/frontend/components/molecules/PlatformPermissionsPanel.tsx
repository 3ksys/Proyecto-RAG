/**
 * PlatformPermissionsPanel.tsx — Pure presentation molecule. PR6-B-FE,
 * unidad B-FE.3.
 *
 * Los 5 permisos de plataforma de un Nivel (B-BE.3, api-endpoints
 * §put-platform-permissions-de-un-nivel), en el mismo orden de catálogo que
 * `PlatformPermissionsState` declara. Cada uno es un `Switch` — el llamante
 * (`RoleAreaDetail.tsx`) posee el estado y decide cuándo persistir (compone
 * el body completo de 5 claves antes de llamar `usePutLevelPlatformPermissions`).
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 */

import { Switch } from "@/components/ui/switch";
import type { PlatformPermissionsState } from "@/types/api";

const PERMISSION_LABELS: Array<{ key: keyof PlatformPermissionsState; label: string }> = [
  { key: "crear_proyectos", label: "Crear proyectos" },
  { key: "compartir_conversaciones", label: "Compartir conversaciones" },
  // Reserved, no effect (admin-acceso-completo-y-shell D7): sources are Admin-only, so no
  // route reads this key. The visible copy is an open product question; do not change it here.
  { key: "gestionar_fuentes_propias", label: "Gestionar fuentes propias" },
  { key: "marcar_no_relevante", label: "Marcar no relevante" },
  { key: "ver_consumo", label: "Ver consumo" },
];

export interface PlatformPermissionsPanelProps {
  state: PlatformPermissionsState;
  onToggle: (key: keyof PlatformPermissionsState, checked: boolean) => void;
}

export function PlatformPermissionsPanel({ state, onToggle }: PlatformPermissionsPanelProps) {
  return (
    <div className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
      <h3 className="text-sm font-medium text-foreground">
        Permisos de uso dentro del área
      </h3>
      <ul className="flex flex-col gap-3">
        {PERMISSION_LABELS.map(({ key, label }) => (
          <li key={key} className="flex items-center justify-between gap-4">
            <span className="text-sm text-card-foreground">{label}</span>
            <Switch
              aria-label={label}
              checked={state[key]}
              onCheckedChange={(checked) => onToggle(key, checked)}
            />
          </li>
        ))}
      </ul>
    </div>
  );
}
