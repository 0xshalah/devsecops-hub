# syntax=docker/dockerfile:1.7

FROM node:24-alpine AS deps
WORKDIR /app
RUN apk add --no-cache libc6-compat
COPY package.json package-lock.json* bun.lock* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund

FROM node:24-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .

ARG NEXT_PUBLIC_INSFORGE_URL=""
ARG NEXT_PUBLIC_INSFORGE_ANON_KEY=""
ARG NEXT_PUBLIC_ALLOW_SELF_SIGNUP="false"
ARG NEXT_PUBLIC_ENABLE_GITHUB_SSO="false"
ARG NEXT_PUBLIC_OIDC_PROVIDER_ID=""
ARG NEXT_PUBLIC_SENTRY_DISABLED="1"

ENV NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production \
    DOCKER_BUILD=1 \
    NEXT_PUBLIC_INSFORGE_URL=${NEXT_PUBLIC_INSFORGE_URL} \
    NEXT_PUBLIC_INSFORGE_ANON_KEY=${NEXT_PUBLIC_INSFORGE_ANON_KEY} \
    NEXT_PUBLIC_ALLOW_SELF_SIGNUP=${NEXT_PUBLIC_ALLOW_SELF_SIGNUP} \
    NEXT_PUBLIC_ENABLE_GITHUB_SSO=${NEXT_PUBLIC_ENABLE_GITHUB_SSO} \
    NEXT_PUBLIC_OIDC_PROVIDER_ID=${NEXT_PUBLIC_OIDC_PROVIDER_ID} \
    NEXT_PUBLIC_SENTRY_DISABLED=${NEXT_PUBLIC_SENTRY_DISABLED}

RUN npm run build

FROM node:24-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME="0.0.0.0"

RUN addgroup --system --gid 1001 nodejs \
    && adduser --system --uid 1001 --ingroup nodejs nextjs

COPY --from=builder --chown=nextjs:nodejs /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs
EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:3000/').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["node", "server.js"]
