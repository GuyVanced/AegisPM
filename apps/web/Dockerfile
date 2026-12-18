FROM node:22.12.0-alpine AS web-builder

WORKDIR /app
RUN corepack enable && corepack prepare pnpm@9.15.4 --activate

COPY apps/web/package.json apps/web/pnpm-lock.yaml* /app/
RUN pnpm install --frozen-lockfile || pnpm install

COPY apps/web /app
RUN pnpm run build

FROM caddy:2.9.1-alpine AS caddy-runtime

COPY --from=web-builder /app/dist /srv/web
COPY infra/caddy/Caddyfile /etc/caddy/Caddyfile

EXPOSE 80 443
