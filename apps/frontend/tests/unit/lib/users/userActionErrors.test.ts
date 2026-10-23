/**
 * userActionErrors.test.ts — Strict TDD (RED first). usuarios-invitacion-y-borrado, unidad 5.1.
 *
 * Los rechazos de gestión de usuarios traen un `code` cerrado como extensión del
 * problem+json (`api-endpoints §los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado`).
 * La UI decide la copia por `problem.code` y NUNCA por `status`: cuatro de los
 * ocho códigos comparten 409 y dos comparten 429, así que una decisión por
 * status no puede distinguirlos (mutante M38).
 *
 * Spec: frontend-app-shell §el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado,
 * §el-alta-de-usuario-no-promete-un-mail-que-no-se-envia.
 */

import { describe, it, expect } from "vitest";
import {
  USER_ACTION_ERROR_CODES,
  joinAllowedDomains,
  userActionErrorCopy,
  userActionTimeoutCopy,
} from "@/lib/users/userActionErrors";
import type { UserActionErrorCode } from "@/types/api";

/** El status REAL de cada código (handler de `UserManagementError` del backend). */
const STATUS_BY_CODE: Record<UserActionErrorCode, number> = {
  email_domain_not_allowed: 422,
  self_action_forbidden: 422,
  user_not_pending: 409,
  user_referenced: 409,
  last_active_admin: 409,
  invitations_disabled: 409,
  invitation_cooldown: 429,
  invitation_daily_limit: 429,
};

/** La copia literal de la tabla de la spec (contexto: acciones del modal). */
const EXPECTED_COPY: Record<UserActionErrorCode, string> = {
  invitation_cooldown: "Ya enviamos una invitación hace menos de un minuto.",
  invitation_daily_limit: "Ya se enviaron 5 invitaciones en las últimas 24 horas.",
  user_not_pending: "Este usuario ya no está pendiente. Actualizá la lista.",
  last_active_admin:
    "No se puede desactivar: es el último administrador activo de la organización.",
  self_action_forbidden: "No podés eliminar ni desactivar tu propio usuario.",
  user_referenced: "No se puede eliminar este usuario. Desactivalo en su lugar.",
  invitations_disabled: "El envío de invitaciones no está habilitado.",
  email_domain_not_allowed: "Solo se pueden invitar mails de tekiio.com.",
};

/** La forma estructural de un `ApiError` con problem+json — sin importar la clase. */
function rejection(code: UserActionErrorCode, status = STATUS_BY_CODE[code]) {
  const problem: Record<string, unknown> = {
    type: "https://mobeats.io/problems/user-management",
    status,
    detail: "User management rejection.",
    code,
  };
  if (code === "email_domain_not_allowed") problem.allowed_domains = ["tekiio.com"];
  if (code === "invitation_cooldown" || code === "invitation_daily_limit") {
    problem.retry_after_seconds = 60;
  }
  return { name: "ApiError", status, detail: "User management rejection.", problem };
}

describe("userActionErrorCopy", () => {
  it("test_user_action_error_maps_each_code_to_its_copy", () => {
    // El conjunto cerrado es exactamente el de la spec: ni uno más, ni uno menos.
    expect([...USER_ACTION_ERROR_CODES].sort()).toEqual(Object.keys(EXPECTED_COPY).sort());

    for (const code of USER_ACTION_ERROR_CODES) {
      expect(userActionErrorCopy(rejection(code), "action"), code).toBe(EXPECTED_COPY[code]);
    }

    // Ocho copias distintas: los cuatro 409 y los dos 429 no colapsan en una.
    const copies = USER_ACTION_ERROR_CODES.map((code) =>
      userActionErrorCopy(rejection(code), "action")
    );
    expect(new Set(copies).size).toBe(8);

    // Decide por `code`, no por `status`: el mismo code con otro status (o sin
    // status) da la misma copia...
    expect(userActionErrorCopy(rejection("user_not_pending", 500), "action")).toBe(
      EXPECTED_COPY.user_not_pending
    );
    expect(
      userActionErrorCopy({ problem: { code: "invitation_daily_limit" } }, "action")
    ).toBe(EXPECTED_COPY.invitation_daily_limit);
    // ...y un status sin code conocido no decide nada: cae en el criterio genérico.
    expect(userActionErrorCopy({ status: 409, problem: { status: 409 } }, "action")).toBeNull();
    expect(userActionErrorCopy({ status: 429 }, "action")).toBeNull();
    expect(
      userActionErrorCopy({ status: 409, problem: { code: "un_code_nuevo" } }, "action")
    ).toBeNull();
    expect(userActionErrorCopy({ status: 409, problem: { code: 42 } }, "action")).toBeNull();
    expect(userActionErrorCopy(new Error("boom"), "action")).toBeNull();
    expect(userActionErrorCopy(null, "action")).toBeNull();
    // El `detail` en inglés del backend nunca es la copia.
    for (const copy of copies) expect(copy).not.toMatch(/rejection/i);
  });
});

describe("joinAllowedDomains", () => {
  it("test_user_action_error_joins_allowed_domains_with_o", () => {
    expect(joinAllowedDomains(["tekiio.com"])).toBe("tekiio.com");
    expect(joinAllowedDomains(["tekiio.com", "tekiio.com.ar"])).toBe("tekiio.com o tekiio.com.ar");
    expect(joinAllowedDomains(["a.com", "b.com", "c.com"])).toBe("a.com, b.com o c.com");
    expect(joinAllowedDomains(["a.com", "b.com", "c.com", "d.com"])).toBe(
      "a.com, b.com, c.com o d.com"
    );

    // Y la copia de cada contexto se arma desde `allowed_domains`, nunca a mano.
    const domainRejection = {
      status: 422,
      problem: {
        code: "email_domain_not_allowed",
        allowed_domains: ["tekiio.com", "tekiio.com.ar"],
      },
    };
    expect(userActionErrorCopy(domainRejection, "create")).toBe(
      "Solo se pueden dar de alta mails de tekiio.com o tekiio.com.ar."
    );
    expect(userActionErrorCopy(domainRejection, "action")).toBe(
      "Solo se pueden invitar mails de tekiio.com o tekiio.com.ar."
    );

    // Sin lista utilizable no se inventa una: cae en el criterio genérico.
    expect(
      userActionErrorCopy({ status: 422, problem: { code: "email_domain_not_allowed" } }, "create")
    ).toBeNull();
    expect(
      userActionErrorCopy(
        { status: 422, problem: { code: "email_domain_not_allowed", allowed_domains: [] } },
        "action"
      )
    ).toBeNull();
  });
});

describe("userActionTimeoutCopy — un corte por tiempo no es un rechazo (review RESILIENCE-001)", () => {
  const CREATE_TIMEOUT =
    "La creación tardó demasiado. Puede que el usuario se haya creado igual: revisá la lista antes de volver a intentarlo.";
  const RESEND_TIMEOUT =
    "El reenvío tardó demasiado. Puede que la invitación se haya enviado igual: revisá el detalle del usuario antes de reintentar.";

  it("test_user_action_timeout_copy_never_invites_a_retry_and_says_what_to_check", () => {
    expect(typeof userActionTimeoutCopy).toBe("function");
    // El marcador ESTRUCTURAL de `ApiTimeoutError`, sin importar `lib/api/client.ts`.
    const timedOut = { name: "ApiTimeoutError", timeout: true, timeoutMs: 20_000 };

    expect(userActionTimeoutCopy(timedOut, "create")).toBe(CREATE_TIMEOUT);
    expect(userActionTimeoutCopy(timedOut, "resend")).toBe(RESEND_TIMEOUT);
    for (const copy of [CREATE_TIMEOUT, RESEND_TIMEOUT]) {
      expect(copy).not.toMatch(/intentá de nuevo/i);
    }
  });

  it("test_user_action_timeout_copy_is_null_for_anything_that_is_not_a_timeout", () => {
    expect(typeof userActionTimeoutCopy).toBe("function");
    expect(userActionTimeoutCopy({ status: 500 }, "create")).toBeNull();
    expect(userActionTimeoutCopy({ status: 429, problem: { code: "invitation_cooldown" } }, "resend")).toBeNull();
    expect(userActionTimeoutCopy(new Error("Network down"), "resend")).toBeNull();
    expect(userActionTimeoutCopy({ timeout: "true" }, "create")).toBeNull();
    expect(userActionTimeoutCopy(null, "create")).toBeNull();
    expect(userActionTimeoutCopy(undefined, "resend")).toBeNull();
  });
});
