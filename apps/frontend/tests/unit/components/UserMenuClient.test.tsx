/**
 * UserMenuClient.test.tsx — Strict TDD (RED first).
 *
 * Tests: renders nothing when !isAuthed; avatar INITIALS (2 chars, Fase 6 task 6.5/6.12
 * — `getInitial` -> `getInitials`) from name, from email (no name), from sub (no
 * name/email); clicking avatar opens menu and shows email/display name; clicking
 * "Cerrar sesión" calls logout once; click-outside closes.
 *
 * Lote 10 (corrective batch — product decisions D1/D2/D4/D5 from the Figma frame with
 * the user menu OPEN):
 *
 * D1 — the menu is a NAVIGATION surface, not just an identity card. It gains a
 * "Gestión de fuentes" entry (`/sources`). This is the RELOCATED C2 guard: the
 * `AppSidebarClient.tsx` unconditional `/sources` link (4R finding C2) moved here — the
 * shell must never lose its only route to `/sources` again. Since
 * admin-acceso-completo-y-shell the invariant is scoped to the ADMIN SUBJECT: "Gestión
 * de fuentes" and "Sincronización de documentos" are gated by `isAdminSubject(claims)`,
 * and a Área+Nivel member sees no navigation entry at all. `Usuarios` / `Roles y
 * permisos` are Figma-visible but DELIBERATELY DEFERRED to batch #5 (routes don't exist
 * yet); NOT added here.
 * D2 — `getDisplayName` now falls back to the email's local part, not the full address
 * (see `lib/auth/displayName.ts`). This closes the duplicated-identity defect: before
 * this batch, a nameless session showed the SAME full email string on both the primary
 * and secondary line of the menu.
 * D4 — "Cerrar sesión" is neutral (not `text-destructive`) and gains a trailing exit
 * icon — logging out is not a destructive action.
 * D5 — the avatar reuses the SAME M3 container pair the module-card icon chip already
 * uses (`bg-secondary`/`text-secondary-foreground`, Secondary Container `#0d3750` on
 * Secondary `#9fcbf2`), replacing the previous light-on-dark-text `bg-accent` fill.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { fireEvent } from "@testing-library/dom";
import userEvent from "@testing-library/user-event";

// ---------------------------------------------------------------------------
// Mock useAuth — we control what claims look like per test
// ---------------------------------------------------------------------------

const mockLogout = vi.fn().mockResolvedValue(undefined);
const mockUseAuth = vi.fn();

vi.mock("@/lib/auth/useAuth", () => ({
  useAuth: () => mockUseAuth(),
}));

// ---------------------------------------------------------------------------
// Import component AFTER the mock is set up
// ---------------------------------------------------------------------------

import { UserMenuClient } from "@/components/organisms/UserMenuClient";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeAuthState(overrides: {
  isAuthed?: boolean;
  sub?: string;
  email?: string;
  name?: string;
  isAdmin?: boolean;
  adminPermissions?: string[];
  platformPermissions?: string[];
}) {
  const {
    isAuthed = true,
    sub = "u-1",
    email,
    name,
    isAdmin,
    adminPermissions,
    platformPermissions,
  } = overrides;
  return {
    isAuthed,
    claims: isAuthed
      ? {
          sub,
          org_id: "org-1",
          jti: "jti-x",
          exp: 9999999999,
          ...(email !== undefined ? { email } : {}),
          ...(name !== undefined ? { name } : {}),
          ...(isAdmin !== undefined ? { is_admin: isAdmin } : {}),
          ...(adminPermissions !== undefined ? { admin_permissions: adminPermissions } : {}),
          ...(platformPermissions !== undefined
            ? { platform_permissions: platformPermissions }
            : {}),
        }
      : null,
    logout: mockLogout,
    login: vi.fn(),
    status: isAuthed ? ("authed" as const) : ("anon" as const),
  };
}

beforeEach(() => {
  vi.clearAllMocks();
});

// ---------------------------------------------------------------------------
// Scenario: renders nothing when user is not authenticated
// ---------------------------------------------------------------------------

describe("UserMenuClient — unauthenticated", () => {
  it("test_renders_nothing_when_not_authed", () => {
    mockUseAuth.mockReturnValue(makeAuthState({ isAuthed: false }));
    const { container } = render(<UserMenuClient />);
    expect(container.firstChild).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Scenario: avatar initials derivation (2 chars — Fase 6 generalization)
// ---------------------------------------------------------------------------

describe("UserMenuClient — avatar initials", () => {
  it("test_avatar_initials_from_two_word_name", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "María Rodríguez", email: "mr@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    expect(btn).toHaveTextContent("MR");
  });

  it("test_avatar_initials_from_name", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    expect(btn).toHaveTextContent("AG");
  });

  it("test_avatar_initials_from_email_when_no_name", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ email: "zeus@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    expect(btn).toHaveTextContent("ZE");
  });

  it("test_avatar_initials_from_sub_when_no_name_no_email", () => {
    mockUseAuth.mockReturnValue(makeAuthState({ sub: "mysub-user" }));
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    expect(btn).toHaveTextContent("MY");
  });
});

// ---------------------------------------------------------------------------
// Scenario (D5): avatar reuses the module-card icon chip's M3 container pair
// ---------------------------------------------------------------------------

describe("UserMenuClient — avatar fill (D5)", () => {
  it("test_avatar_uses_secondary_container_pair: bg-secondary/text-secondary-foreground, not the previous light bg-accent fill", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    expect(btn.className).toMatch(/\bbg-secondary\b/);
    expect(btn.className).toMatch(/\btext-secondary-foreground\b/);
    expect(btn.className).not.toMatch(/\bbg-accent\b/);
    expect(btn.className).not.toMatch(/\btext-accent-foreground\b/);
  });

  // rebrand-tekiio-ui B1, frontend-home §avatar-reuses-module-card-chip-pair: a 36px
  // circle (w-9/h-9) with 14 Semibold initials (title-sm), replacing the 32px/text-sm one.
  it("test_avatar_is_a_36px_circle_with_title_sm_initials", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    const tokens = btn.className.split(/\s+/);
    expect(tokens).toEqual(expect.arrayContaining(["w-9", "h-9", "rounded-full", "text-title-sm"]));
    expect(tokens).not.toContain("w-8");
    expect(tokens).not.toContain("text-sm");
  });
});

// ---------------------------------------------------------------------------
// Scenario: clicking avatar toggles dropdown
// ---------------------------------------------------------------------------

describe("UserMenuClient — dropdown visibility", () => {
  it("test_dropdown_closed_by_default", () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    // The dropdown panel should not be visible initially
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("test_clicking_avatar_opens_dropdown_with_display_and_email", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    const btn = screen.getByRole("button", { name: /abrir menú de usuario/i });
    await userEvent.click(btn);

    const menu = screen.getByRole("menu");
    expect(menu).toBeInTheDocument();
    expect(within(menu).getByText("Ana García")).toBeInTheDocument();
    expect(within(menu).getByText("ana@tekiio.com")).toBeInTheDocument();
  });

  it("test_dropdown_shows_sub_as_display_when_no_name_no_email", async () => {
    mockUseAuth.mockReturnValue(makeAuthState({ sub: "u-007" }));
    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    expect(within(menu).getByText("u-007")).toBeInTheDocument();
  });

  it("test_dropdown_shows_email_local_part_as_primary_and_full_email_as_secondary_when_no_name (D2): the two lines are distinct strings, no duplicated identity", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ email: "sbenitez@mobeats.io" })
    );
    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    // Primary line: local part only, never the full address.
    expect(within(menu).getByText("sbenitez")).toBeInTheDocument();
    // Secondary line: still the full email — the two lines are distinct strings.
    expect(within(menu).getByText("sbenitez@mobeats.io")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Scenario: "Cerrar sesión" calls logout once
// ---------------------------------------------------------------------------

describe("UserMenuClient — logout", () => {
  it("test_clicking_cerrar_sesion_calls_logout_once", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    // Open the menu
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    // Click logout (role="menuitem" on the button element)
    const logoutBtn = screen.getByRole("menuitem", { name: /cerrar sesión/i });
    await userEvent.click(logoutBtn);

    expect(mockLogout).toHaveBeenCalledTimes(1);
  });

  it("test_cerrar_sesion_is_neutral_not_destructive (D4): logging out is not a destructive action — neutral colour, trailing exit icon", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const logoutBtn = screen.getByRole("menuitem", { name: /cerrar sesión/i });

    expect(logoutBtn.className).not.toMatch(/text-destructive/);
    expect(
      within(logoutBtn).getByTestId("user-menu-logout-icon")
    ).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Scenario (D1, relocated C2): "Gestión de fuentes" navigation entry
// ---------------------------------------------------------------------------

describe("UserMenuClient — Gestión de fuentes (D1, relocated C2)", () => {
  it("test_user_menu_renders_gestion_de_fuentes_link: the shell always keeps a live route to /sources for the Admin subject — relocated from AppSidebarClient", async () => {
    // The Admin WITHOUT any admin permission: the entry is gated by the subject shape,
    // not by a named key.
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: true,
        adminPermissions: [],
      })
    );
    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    const sourcesLink = within(menu).getByRole("menuitem", {
      name: /Gestión de fuentes/i,
    });
    expect(sourcesLink).toHaveAttribute("href", "/sources");
    expect(
      within(sourcesLink).getByTestId("user-menu-sources-icon")
    ).toBeInTheDocument();
  });

  // PR6-C: closes the debt `UserMenuClient.tsx:196-201`'s own comment declared
  // pending ("This MUST be gated before a real users endpoint lands") — the
  // endpoint landed in PR2b. Gated with `crear_editar_desactivar_usuarios`,
  // the admin permission the users write surface (`PATCH/POST /users`) uses.
  it("test_user_menu_renders_usuarios_when_permitted", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: true,
        adminPermissions: ["crear_editar_desactivar_usuarios"],
      })
    );

    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    const usuarios = within(menu).getByRole("menuitem", { name: /^Usuarios$/i });
    expect(usuarios).toHaveAttribute("href", "/users");
  });

  it("test_user_menu_hides_usuarios_entry_without_the_permission", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );

    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    expect(within(menu).queryByText(/^Usuarios$/i)).not.toBeInTheDocument();
  });

  // Spec: frontend-app-shell §user-menu-navigation-surface (ampliado por Bloque C).
  it("test_user_menu_renders_areas_and_roles_links_for_a_permitted_admin", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: true,
        adminPermissions: ["crear_editar_eliminar_areas", "configurar_roles_y_permisos"],
      })
    );

    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    expect(
      within(menu).getByRole("menuitem", { name: /^Áreas$/i })
    ).toHaveAttribute("href", "/areas");
    expect(
      within(menu).getByRole("menuitem", { name: /Roles y permisos/i })
    ).toHaveAttribute("href", "/roles-permissions");
  });

  it("test_user_menu_hides_areas_for_a_subject_holding_only_the_catalog_permission", async () => {
    // Este test EXISTE PARA FALSEAR el gate: si alguien vuelve a poner
    // `asignar_area_subarea_nivel` como gate de Áreas, este test se pone rojo y
    // el de arriba sigue verde. Sin él, revertir el gate no rompe nada.
    //
    // `asignar_area_subarea_nivel` solo autoriza LEER el catálogo asignable
    // (`GET /areas`, que consumen NewUserModal/EditUserModal). Un sujeto que
    // tenga solo eso vería la entrada y después tomaría un 403 en el detalle,
    // que `get-detalle-de-area` gatea con `crear_editar_eliminar_areas`.
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: true,
        adminPermissions: ["asignar_area_subarea_nivel"],
      })
    );

    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    expect(
      within(menu).queryByRole("menuitem", { name: /^Áreas$/i })
    ).not.toBeInTheDocument();
  });

  it("test_user_menu_hides_areas_and_roles_links_without_the_permission", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );

    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    expect(within(menu).queryByText(/^Áreas$/i)).not.toBeInTheDocument();
    expect(within(menu).queryByText(/Roles y permisos/i)).not.toBeInTheDocument();
  });

  it("test_user_menu_closes_after_clicking_gestion_de_fuentes (F1, review lote 12): the panel must not survive the client-side navigation to /sources — (app) is a shared route group, so app/(app)/layout.tsx -> AppTopBarClient -> UserMenuClient is NOT remounted by the transition, and a stale open===true would overlay the destination page", async () => {
    // As the Admin subject: for anyone else the entry does not exist.
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: true,
        adminPermissions: [],
      })
    );
    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    const menu = screen.getByRole("menu");
    const sourcesLink = within(menu).getByRole("menuitem", {
      name: /Gestión de fuentes/i,
    });

    await userEvent.click(sourcesLink);

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// drive-sync-event-log 6.9: "Sincronización de documentos"
// (RENOMBRADA desde "Bitácora de sincronización" y movida al final de la lista
//  por `frontend-app-shell §entrada-de-menu-a-la-bitacora-de-sincronizacion`.
//  La RUTA no cambió: sigue siendo `/drive-sync-log`.)
//
// SIN `canDo`, Y ESO ES DELIBERADO: igual que "Gestión de fuentes", la entrada
// se gatea por la FORMA DEL SUJETO (`isAdminSubject`), no por un permiso
// nombrado — ninguna clave de administración nombra la bitácora, y MUST NOT
// inventarse una (admin-acceso-completo-y-shell). El endpoint de la bitácora
// y el de fuentes tienen el mismo alcance, ahora el del sujeto Admin, así que
// las dos entradas siguen yendo juntas. El primer test usa al Admin SIN ningún
// permiso de administración justamente para que un `canDo` agregado "por las
// dudas" lo ponga rojo.
// ---------------------------------------------------------------------------

/**
 * El rótulo, UNA sola vez. La entrada del menú y el `<h1>` de la pantalla
 * destino nombran LA MISMA COSA, y el defecto que esta constante cierra es que
 * diverjan: el menú ya decía "Sincronización de documentos" mientras la pantalla
 * seguía titulando "Bitácora de sincronización", o sea un menú que dice una cosa
 * y lleva a una pantalla que dice otra.
 */
const DRIVE_SYNC_LOG_LABEL = "Sincronización de documentos";

/** El `<h1>` de la pantalla destino, leído del fuente. */
async function readDriveSyncLogHeading(): Promise<string> {
  const { readFileSync } = await import("fs");
  const { resolve } = await import("path");
  const source = readFileSync(
    resolve(process.cwd(), "app/(app)/drive-sync-log/page.tsx"),
    "utf-8"
  );
  // Anclaje anti-vacuidad: si el archivo se moviera o quedara vacío, la
  // asercion de abajo estaría mirando una cadena vacía y pasaría por no haber
  // mirado nada.
  expect(source.length).toBeGreaterThan(500);
  const match = source.match(/<h1[^>]*>([\s\S]*?)<\/h1>/);
  expect(match, "la pantalla destino debe declarar un <h1>").not.toBeNull();
  return (match as RegExpMatchArray)[1].replace(/\s+/g, " ").trim();
}

describe("UserMenuClient — Sincronización de documentos (drive-sync-event-log)", () => {
  it("test_user_menu_renders_the_drive_sync_log_link_for_the_admin_subject", async () => {
    // El Admin SIN `admin_permissions`: el gate es la forma del sujeto, no una clave.
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: true,
        adminPermissions: [],
      })
    );
    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );

    const menu = screen.getByRole("menu");
    const logLink = within(menu).getByRole("menuitem", {
      name: /Sincronización de documentos/i,
    });
    expect(logLink).toHaveAttribute("href", "/drive-sync-log");

    // Y NO QUEDA NINGUNA ENTRADA CON EL RÓTULO VIEJO. La mitad que importa del
    // renombre: cambiar el rótulo y dejar la entrada vieja en otro lado pasa la
    // asercion de arriba.
    expect(
      within(menu).queryByRole("menuitem", { name: /Bitácora de sincronización/i })
    ).not.toBeInTheDocument();

    // Y LA PANTALLA DESTINO SE TITULA IGUAL QUE LA ENTRADA. Sin esta mitad, el
    // menú y la pantalla pueden volver a divergir sin que nada se ponga rojo:
    // el rotulo se renombro en un batch y el `<h1>` quedo con el nombre viejo.
    expect(logLink.textContent).toContain(DRIVE_SYNC_LOG_LABEL);
    expect(await readDriveSyncLogHeading()).toBe(DRIVE_SYNC_LOG_LABEL);

    // La asercion de ORDEN que vivía aca —`items.slice(0, 2) === ["/sources",
    // "/drive-sync-log"]`— se RETIRÓ: las dos entradas sin gate ya no van al
    // principio sino al final, asi que era falsa, y ademas contradecia el
    // requirement de orden. El orden lo norman ahora
    // `test_user_menu_entries_follow_the_declared_order` y su hermano de gates,
    // que assertean la lista COMPLETA en vez de un prefijo.
  });

  it("test_user_menu_closes_when_navigating_to_the_drive_sync_log", async () => {
    // Mata al mutante que borra el `onClick`: una transición dentro del grupo
    // `(app)` NO remonta `AppTopBarClient` -> `UserMenuClient`, así que un
    // `open === true` sobreviviente deja el dropdown tapando la bitácora.
    // Como sujeto Admin: para cualquier otro la entrada no existe.
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: true,
        adminPermissions: [],
      })
    );
    render(<UserMenuClient />);
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );

    const logLink = within(screen.getByRole("menu")).getByRole("menuitem", {
      name: /Sincronización de documentos/i,
    });
    await userEvent.click(logLink);

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// frontend-app-shell §el-orden-de-las-entradas-del-menu-de-usuario-es-normativo
//
// EL ORDEN ES UNA PROPIEDAD DE LA LISTA, NO DEL SUBCONJUNTO QUE LE TOCO A UN
// ROL. Por eso hay dos tests y no uno: el segundo es el que distingue "el orden
// esta escrito asi" de "el orden sobrevive a los gates".
//
// Que "Gestión de fuentes" y "Sincronización de documentos" vayan al final es
// jerarquia visual, no alcance. Su gate es el SUJETO ADMIN
// (admin-acceso-completo-y-shell): un Miembro de área no ve ninguna entrada de
// navegacion, solo "Cerrar sesión".
// ---------------------------------------------------------------------------

const NAV_ORDER = [
  "/areas",
  "/users",
  "/roles-permissions",
  "/sources",
  "/drive-sync-log",
] as const;

const ALL_ADMIN_PERMISSIONS = [
  "crear_editar_eliminar_areas",
  "crear_editar_subareas",
  "vincular_carpetas_drive",
  "crear_editar_desactivar_usuarios",
  "configurar_roles_y_permisos",
];

/** The menu's NAVIGATION entries, in DOM order. "Cerrar sesión" is a
 *  `menuitem` too but carries no `href`, so it is excluded by construction
 *  rather than by a slice that would silently drift if an entry were added. */
function navHrefs(menu: HTMLElement): (string | null)[] {
  return within(menu)
    .getAllByRole("menuitem")
    .map((item) => item.getAttribute("href"))
    .filter((href): href is string => href !== null);
}

async function openMenu() {
  await userEvent.click(
    screen.getByRole("button", { name: /abrir menú de usuario/i })
  );
  return screen.getByRole("menu");
}

describe("UserMenuClient — el orden de las entradas es normativo", () => {
  it("test_user_menu_entries_follow_the_declared_order", async () => {
    // LA LISTA COMPLETA Y EN ORDEN, no una asercion de pertenencia: `toContain`
    // por entrada pasa con CUALQUIER permutacion, que es exactamente el defecto
    // que este requirement previene.
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: true,
        adminPermissions: ALL_ADMIN_PERMISSIONS,
      })
    );
    render(<UserMenuClient />);
    const menu = await openMenu();

    expect(navHrefs(menu)).toEqual([...NAV_ORDER]);
  });

  it("test_user_menu_order_is_stable_when_gated_entries_are_hidden", async () => {
    // El Admin sin los tres permisos que gatean "Áreas" ni
    // `crear_editar_desactivar_usuarios` (`configurar_roles_y_permisos` es su minimo
    // no destildable). Dos gateadas desaparecen y las tres restantes MUST conservar
    // su orden RELATIVO.
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: true,
        adminPermissions: ["configurar_roles_y_permisos"],
      })
    );
    render(<UserMenuClient />);
    const menu = await openMenu();

    expect(navHrefs(menu)).toEqual(["/roles-permissions", "/sources", "/drive-sync-log"]);
  });

  it("test_user_menu_hides_sources_and_sync_entries_for_a_member", async () => {
    // Un Miembro de área CON los 5 permisos de plataforma: sin ellos, un gate por
    // `gestionar_fuentes_propias` pasaria este test.
    mockUseAuth.mockReturnValue(
      makeAuthState({
        name: "Ana García",
        email: "ana@tekiio.com",
        isAdmin: false,
        platformPermissions: [
          "crear_proyectos",
          "compartir_conversaciones",
          "gestionar_fuentes_propias",
          "marcar_no_relevante",
          "ver_consumo",
        ],
      })
    );
    render(<UserMenuClient />);
    const menu = await openMenu();

    expect(navHrefs(menu)).toEqual([]);
    expect(
      within(menu).queryByRole("menuitem", { name: /Gestión de fuentes/i })
    ).not.toBeInTheDocument();
    expect(
      within(menu).queryByRole("menuitem", { name: /Sincronización de documentos/i })
    ).not.toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: /Cerrar sesión/i })).toBeInTheDocument();
  });

  it.each(NAV_ORDER.map((href) => [href]))(
    "test_every_user_menu_entry_closes_the_menu_on_navigation: %s",
    async (href) => {
      // Reordenar es MOVER BLOQUES, y el modo de falla propio de ese movimiento
      // es perder un `onClick` en el camino. `(app)` es un grupo de rutas
      // compartido: la transicion no remonta este componente, asi que un
      // `open === true` sobreviviente deja el dropdown tapando la pantalla
      // destino. Los dos tests puntuales que ya existian —fuentes y bitacora—
      // no cubren las tres gateadas.
      mockUseAuth.mockReturnValue(
        makeAuthState({
          name: "Ana García",
          email: "ana@tekiio.com",
          isAdmin: true,
          adminPermissions: ALL_ADMIN_PERMISSIONS,
        })
      );
      render(<UserMenuClient />);
      const menu = await openMenu();

      const entry = within(menu)
        .getAllByRole("menuitem")
        .find((item) => item.getAttribute("href") === href);
      expect(entry, `no menuitem for ${href}`).toBeDefined();

      await userEvent.click(entry as HTMLElement);

      expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    }
  );
});

// ---------------------------------------------------------------------------
// Scenario: click-outside closes the dropdown
// ---------------------------------------------------------------------------

describe("UserMenuClient — click-outside", () => {
  it("test_click_outside_closes_dropdown", async () => {
    mockUseAuth.mockReturnValue(
      makeAuthState({ name: "Ana García", email: "ana@tekiio.com" })
    );
    render(
      <div>
        <div data-testid="outside">Outside</div>
        <UserMenuClient />
      </div>
    );
    // Open menu
    await userEvent.click(
      screen.getByRole("button", { name: /abrir menú de usuario/i })
    );
    expect(screen.getByRole("menu")).toBeInTheDocument();

    // Click outside (camelCase per testing-library API)
    fireEvent.mouseDown(screen.getByTestId("outside"));
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });
});
