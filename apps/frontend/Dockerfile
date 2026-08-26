# Multi-stage Dockerfile for Next.js 14 frontend (design §9, task 0.6).
# Produces a standalone Next.js bundle — minimal runtime image on node:alpine.
# Naming: mobeats-kb-frontend (ADR-014).
# Port: 3000 (default Next.js port).
# Health: GET /api/health → 200 OK.

# =============================================================================
# Stage 1: deps — install ALL npm dependencies (including devDeps for build)
# =============================================================================
FROM node:20-alpine AS deps
WORKDIR /app

# Install libc6-compat for native modules on Alpine
RUN apk add --no-cache libc6-compat

COPY package.json package-lock.json* ./
# Use npm install instead of npm ci to handle cross-platform lockfile differences
# (Windows-generated lockfile may omit Linux-specific optional packages)
RUN npm install --frozen-lockfile 2>/dev/null || npm install

# =============================================================================
# Stage 2: builder — build the Next.js standalone bundle
# =============================================================================
FROM node:20-alpine AS builder
WORKDIR /app

COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Build-time environment variables (public env vars baked into the bundle)
# These are overridable at deploy time via .env.local or CI build args.
# Defaults here are the LOCAL profile (Keycloak) — untouched by identity-authz-and-areas
# S2 on purpose, local dev keeps Keycloak. Google (dev/prod) is supplied via
# --build-arg by .gitlab/ci/build.yml, never by editing these defaults.
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_OIDC_ISSUER=http://localhost:8080/realms/mobeats
ARG NEXT_PUBLIC_OIDC_CLIENT_ID=mobeats-frontend
ARG NEXT_PUBLIC_OIDC_REDIRECT_URI=http://localhost:3000/auth/callback
# NEXT_PUBLIC_COGNITO_DOMAIN RETIRADO (identity-authz-and-areas S2): Cognito se da de
# baja y el logout ya no redirige a ningún hosted-UI — ver lib/auth/oidc.ts::logout.

ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_OIDC_ISSUER=$NEXT_PUBLIC_OIDC_ISSUER
ENV NEXT_PUBLIC_OIDC_CLIENT_ID=$NEXT_PUBLIC_OIDC_CLIENT_ID
ENV NEXT_PUBLIC_OIDC_REDIRECT_URI=$NEXT_PUBLIC_OIDC_REDIRECT_URI

# Disable Next.js telemetry during CI builds
ENV NEXT_TELEMETRY_DISABLED=1

RUN npm run build

# =============================================================================
# Stage 3: runner — minimal runtime image
# =============================================================================
FROM node:20-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

# Create non-root user for security
RUN addgroup --system --gid 1001 nodejs \
    && adduser --system --uid 1001 nextjs

# Copy standalone output (Next.js standalone mode — next.config.mjs output: "standalone")
# public/ directory is optional — only copy if it exists
COPY --from=builder /app/public* ./public/

# Set correct permissions for the .next directory
RUN mkdir .next && chown nextjs:nodejs .next

COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs

EXPOSE 3000

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -qO- http://localhost:3000/api/health || exit 1

CMD ["node", "server.js"]
