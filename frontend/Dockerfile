FROM node:24-slim AS base
RUN npm install -g pnpm@12.6.0
WORKDIR /app

FROM base AS deps
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

FROM base AS build
# Rewrites are serialised into the build, so the API origin is a build arg.
ARG API_URL=http://api.ledgerline.local:8080
ARG NEXT_PUBLIC_GRAFANA_URL=http://localhost:3000
ARG AGENT_MAX_SECONDS=120
ENV API_URL=$API_URL NEXT_PUBLIC_GRAFANA_URL=$NEXT_PUBLIC_GRAFANA_URL AGENT_MAX_SECONDS=$AGENT_MAX_SECONDS NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN pnpm build

FROM node:24-slim AS runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
