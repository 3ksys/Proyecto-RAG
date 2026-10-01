# Exploration — rebrand-tekiio-ui

Lane: **Medio** (several modules + one new UI component; no migration, no auth-flow change).
Source of truth: Figma file `7325bmdNoMfqj4s4vtkvyV`, page `902:11743` (dark M3). Frontend: `apps/frontend`
(Next 14 App Router, Tailwind 3 + CSS variables in `app/globals.css`, shadcn-style `components/ui/*`, dark-only).

> Figma's generated code carries **light-theme fallbacks** in `var(--x, #hex)`. Never copy them; the
> resolved dark values below come from `get_variable_defs`.

## Decisions (user, 2026-09-30)

1. Login keeps **Google sign-in only**. The email/password fields, "Mantener sesión" and
   "¿Olvidaste tu contraseña?" shown in Figma are NOT implemented; only the visual style is applied.
2. Chat gets a **single-select "Área de consulta"** selector (Todas = `scope_kind: general`, or one
   area = `scope_kind: area` + `area_id`). No backend change.
3. **Multi-area selection is OUT of scope** — separate later change (Grande: `/query` takes a single
   `area_id`, conversation stores one `(scope_kind, area_id)` pair behind a DB check constraint).
4. The existing **"Colección" selector stays** in chat, restyled, next to "Área de consulta" in the
   navbar (still only shown when the user has more than one collection).
5. Favicon: Figma has no favicon/isotype node. Derive an SVG favicon from the wordmark's teal mark;
   flag as pending marketing confirmation.

## Frame map

| Screen | Figma frame |
|---|---|
| Login | 906:21520 |
| Inicio | 1868:2726 (sidebar 1873:18574) |
| Áreas list | 2411:33336 |
| Area detail | 2422:45947 (all linked) · 2413:35248 (Pendiente variant) |
| Proyectos | 2392:16824 |
| Chat empty | 1873:18619 |
| Chat conversation | 1873:18676 / 1873:18677 · sources panel 1873:18764 · Por área variant 909:22129 |

## Token delta (`app/globals.css`)

| Token | Current | Target |
|---|---|---|
| background | #0f0f0f | #0f0f0f (same) |
| card/surface | #1e1f20 | #1e1f20 (same) |
| foreground / on-surface | #dee3e6 | same |
| muted / surface-variant, border | #40484c | same |
| muted-fg / on-surface-variant | #cac4d0 | same |
| input / outline | #8a9296 | same |
| primary | #afe9ef | **#89f0ff** |
| primary-fg / on-primary | #11646c | **#005962** |
| on-primary-container | — | **#cbf8ff** (new) |
| secondary | #0d3750 | **#a8bebb** (main filled-button color) |
| secondary-fg / on-secondary | #9fcbf2 | **#112524** |
| secondary-container | — | **#1f3331** (new) |
| on-secondary-container | #c7e1f1 | **#cae1dd** |
| on-secondary-fixed | — | **#041816** (new; General card bg) |
| destructive / error | #ffb4ab | same |
| success | #a2ecd8 | same |
| success-container / on- | — | **#147b5f / #d0f3ea** (new) |
| warning | #f3c96b | **#f7dda4** |
| warning-container / on- | — | **#a47408 / #f9edd1** (new) |
| state layers | — | secondary 16% `#a8bebb29`, on-primary-container 16% `#cbf8ff29`, outline 8% `#938f9914`, on-surface 10% `#e6e0e91a` |

Known guard impact: `tests/unit/token-contrast.test.ts` pins on-primary to `185 73% 25%` (#11646c) — must
be updated to #005962 with the reason. `token-ledger.test.ts` requires a real `.tsx` consumer for every
new alias token. `no-light-mode-tokens.test.ts` must keep passing (dark only).

## Typography

- Headline L/M/S and Title Large: **Space Grotesk** (replaces Familjen Grotesk → `--font-display`).
- Everything else: **Inter** (replaces Wix Madefor Text → `--font-sans`). Load both via `next/font/google`.
- Scale (size/line-height, tracking): headline-lg SG Medium 32/40 · headline-md SG Medium 28/36 (page
  titles) · headline-sm SG Medium 24/32 · title-lg SG 22/28 · title-md Inter 16/24 .15 · title-sm Inter
  14/20 .1 · body-lg Inter 16/24 .5 · body-md Inter 14/20 .25 · body-sm Inter 12/16 .4 · label-lg Inter
  14/20 .1 · label-md Inter 12/16 .5 · label-sm Inter 11/16 .5.
- Current code: ~370 raw `text-xs/sm/base/lg/2xl` vs ~20 M3-scale uses. Scope: migrate the screens in
  this change to the M3 scale; do not sweep unrelated admin screens.
- The Figma chat headings use "Wix Madefor Text Bold" — designer slip; use Inter.

## Radii / shadows

Radii: 4, 8, 12, 16, 20, 28, full. Shadows: containers `0 1px 1.5px rgba(0,0,0,.1)`; folder cards
`0 1px 3px rgba(0,0,0,.1)`; menus (elev 3) `0 1px 3px rgba(0,0,0,.3), 0 4px 8px 3px rgba(0,0,0,.15)`;
sources panel `-8px 0 6px rgba(0,0,0,.05), -4px 0 2px rgba(0,0,0,.1)`.

## Logo

`components/atoms/TekiioWordmark.tsx` (inline SVG; used in login and `AppSidebar`). Target colors:
letters `#F0F2E3` (cream), mark `#28B7C7` (currently `#27b7c7`). Clean vector exported from Figma
node 2579:39407 (104.67×29.91). Sizes: login 105×30, sidebar 87×25.

## Per screen

**Shell** — sidebar 309w surface, pad 24/8/32; logo px12 pb20; nav column border-left 1px
rgba(64,72,76,.5); primary items ("Nueva consulta", "Proyectos") min-h 48 px16 py10 icon 20 gap 12,
14 Medium on-surface; section headers 12 Semibold uppercase outline px16 py6; project items min-h 36
14 Medium on-surface-variant; consulta items 14 Medium on-surface-variant ellipsis + meta 12 Regular
outline ("Área · [folder] Proyecto"). Navbar user block: name 14 Semibold, role 12 Medium
on-surface-variant; avatar 36 circle secondary-container bg, initials 14 Semibold secondary.

**Login** — card 611w surface radius 20 p40 gap 24; glow: centered 476px circle `#a8bebb` opacity .5
blur ~150px (replaces `bg-cta/10` halo); title SG Medium 32/40; subtitle SG Regular 22/28 outline;
divider; Google button styled as Figma "Ingresar": full width, secondary bg, radius 8, px24 py16,
16 Medium on-secondary, leading icon; footer lock 16 + "Acceso restringido - solo personal Tekiio"
14 Medium outline gap 8. OIDC/PKCE flow untouched.

**Inicio** — vertically centered (pb80), gap 40 heading→grid. Heading 2 lines SG Medium 32/40,
subtitle SG Regular 22/28. Grid 3 cols × 400px gap 32. **General card** spans 3 cols: bg #041816,
1.5px border #005962, radius 12, pl20 pr32 py24 gap 32, icon tile secondary@16% radius 12 p10 search
24, title SG Medium 22/28, description Inter Medium 16/24, trailing arrow 24. **Area card** 400×78
surface, 1px border #112524, radius 12, pl20 pr32, horizontal title + arrow. **Own area** (`is_own_area`)
border 1px #cbf8ff + chip "Tu área" (#cbf8ff29 bg, radius 20, px12 py2, 12 Medium .5 #cbf8ff). Copy
fix: Figma says "Tú area" → use "Tu área".

**Áreas list** — title SG Medium 28/36, subtitle 16 Medium. Filters: search 425×50 outlined with
leading icon; "Estado de conexión" select 210×50 with floating label; "Nueva área" secondary bg radius
12 px16 py10 add 20 14 Medium on-secondary. Table container surface radius 8 p16 shadow; header 12
Medium px16 py20 border-b outline-variant; rows 52h p16 14 Regular, border-b surface-variant. Status: 6px
dot + 14 Medium text, same color: success (3/3), warning (1–2/3), error (0/3). Pagination (existing
`TablePagination`) restyled; disabled at 38% opacity.

**Area detail** — "Volver a áreas" text button arrow_back 20 14 Medium secondary; title SG 28/36.
Carpetas container surface radius 8 p16 gap 16, header SG Medium 22/28 + 16 Medium description.
3 folder cards: bg outline@8%, radius 8, p24 gap 20, shadow; header icon 20 + SG Medium 22; badge
"Vinculada" h32 success-container bg radius 20 px12 py6 14 Medium on-success-container; "Pendiente"
badge warning-container / on-warning-container; description 14 Regular; "Cambiar" outlined full width
1px #cbf8ff radius 12 px16 py10 pencil 20 14 Medium #cbf8ff; unlinked state "Vincular carpeta" filled
primary bg on-primary text. Subáreas container: "Agregar subárea" text button add 20 14 Medium primary;
rows 52h 14 Medium border-b surface-variant; delete trash 24 error color right-aligned.

**Proyectos** — title SG 28/36; "Ordenar por" select 311×50 (existing sort); "Nuevo proyecto"
secondary button; grid **4 cols** gap 24 (responsive fallback below); card surface 1px #112524 border
radius 12 px20 py24 gap 16, title SG Medium 22 + push_pin 20 when pinned, more_vert 24, date 16
Regular outline.

**Chat** — navbar "Área de consulta:" 16 Medium outline + value 16 Semibold on-surface + chevron 24;
in a conversation the area value turns outline grey and the chat title becomes the dropdown. Area menu:
single-select; style like the user menu (radius 16, elevation 3, items 44h p12, 14 Medium); the navy
highlight in the screenshot is NOT a palette color — use a state layer. Empty state: icon tile 44px
#112524 radius 12 p10 manage_search 24; title SG Medium 22/28; subtitle 14 Medium; suggestion chips
secondary-container bg h32 radius 20 px12 py6 16 Medium .15 on-secondary-container, wrap gap 12/20 max-w
1190 centered. Composer: field 50h outlined radius 4, placeholder 50% opacity, gap 16; "Enviar" 102×48
radius 12, disabled on-surface@10% bg content 38%. User bubble right-aligned secondary-container radius
28 px20 py10 16 Regular. Assistant answer: NO card, px20 py10 Inter 16/24. Inline citation badge
secondary bg round min-w 16 px4 11 Medium on-secondary. "Fundamentado en N fuentes" manage_search 20 +
14 Medium secondary + chevron 16. Feedback row icons 20 gap 16. Follow-ups = suggestion chip style.
Sources panel 489w surface border-l surface-variant side shadow px24 pt24 gap 20; header "Fuentes" SG
Medium 24/32 + close 24; items 1px outline border radius 8 pl8 pr16 py8 gap 10: number badge, filename
14 Regular, "N fragmento(s)" 12 Regular on-surface-variant, link icon 16.
