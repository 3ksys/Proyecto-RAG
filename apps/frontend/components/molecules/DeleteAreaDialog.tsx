/**
 * DeleteAreaDialog.tsx — la confirmación de "Eliminar área"
 * (areas-eliminar-y-ordenar, unidad F3).
 *
 * Hermano de `DeletePersonalProjectDialog`, no una generalización: el texto
 * es la conducta, y acá dice lo contrario que aquél — borrar un Área es
 * irreversible y se lleva sus subáreas sin usuarios y los accesos configurados
 * que la nombran: los de sus Niveles y los que Niveles de OTRAS áreas tenían
 * sobre ella (areas-accesos-no-bloquean-borrado). Lo segundo es configuración
 * de otra área, por eso se avisa siempre y no sólo cuando la hay: el cliente
 * no conoce esos accesos sin pedirlos.
 *
 * PURO y controlado: el llamador es dueño de `open`, de la mutación y del
 * texto del error (ya resuelto por `areaDeleteErrorMessage`). Nada acá emite
 * una petición, que es la mitad del requirement: sin confirmar no se pide
 * nada.
 *
 * Mientras el borrado está en vuelo se bloquean confirmar, cancelar, la X y
 * Escape: un segundo `mutate` descartaría el `onSuccess` por llamada del
 * primero (el que navega).
 *
 * Spec: areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo.
 */

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";

export interface DeleteAreaDialogProps {
  open: boolean;
  /** El nombre exacto del Área que se va a eliminar. */
  areaName: string;
  /** Si el Área tiene subáreas: el texto avisa que las que no tienen usuarios se eliminan con ella. */
  hasSubareas: boolean;
  onConfirm: () => void;
  /** Se llama con `false` al cancelar o descartar; el llamador lo aplica a `open`. */
  onOpenChange: (open: boolean) => void;
  /** True mientras el borrado está en vuelo — deshabilita confirmar, cancelar, la X y Escape. */
  isPending: boolean;
  /** El motivo del fallo, ya resuelto; `null` cuando no hay error. */
  errorMessage: string | null;
}

export function DeleteAreaDialog({
  open,
  areaName,
  hasSubareas,
  onConfirm,
  onOpenChange,
  isPending,
  errorMessage,
}: DeleteAreaDialogProps) {
  function handleOpenChange(nextOpen: boolean) {
    if (isPending && !nextOpen) return;
    onOpenChange(nextOpen);
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent closeDisabled={isPending}>
        <DialogHeader>
          <DialogTitle>{`¿Eliminar el área "${areaName}"?`}</DialogTitle>
          <DialogDescription>
            Esta acción no se puede deshacer.
            {hasSubareas && " Sus subáreas sin usuarios también se eliminan."}
            {" También se eliminan los accesos configurados de sus niveles y los accesos que " +
              "niveles de otras áreas tenían sobre esta área."}
          </DialogDescription>
        </DialogHeader>

        {errorMessage && (
          <p
            data-testid="delete-area-error-message"
            role="alert"
            className="text-sm text-destructive"
          >
            {errorMessage}
          </p>
        )}

        <DialogFooter>
          <button
            type="button"
            onClick={() => handleOpenChange(false)}
            disabled={isPending}
            className="rounded-md border border-input px-4 py-2 text-sm font-medium text-foreground shadow-sm hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={isPending}
            aria-busy={isPending}
            className="rounded-md bg-destructive px-4 py-2 text-sm font-medium text-destructive-foreground shadow-sm hover:bg-destructive/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            {isPending ? "Eliminando..." : "Eliminar área"}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
