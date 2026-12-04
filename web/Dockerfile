# The web image: the static site built here, served by Caddy (deployment §4: "Caddy with the static site baked in").
# Built from the repository root so it can take deploy/caddy/Caddyfile:
#   docker build -f web/Dockerfile --build-arg NEXT_PUBLIC_GOOGLE_CLIENT_ID=... -t kpp-web .
# One image serves staging and production: the site calls /api on its own hostname, and the Google OAuth client lists
# both origins.

FROM node:22-alpine AS build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
ARG NEXT_PUBLIC_GOOGLE_CLIENT_ID=""
ENV NEXT_PUBLIC_GOOGLE_CLIENT_ID=${NEXT_PUBLIC_GOOGLE_CLIENT_ID} \
    NEXT_PUBLIC_API_URL="" \
    NEXT_PUBLIC_DEV_SIGN_IN=false \
    NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM caddy:2-alpine
COPY deploy/caddy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /web/out /srv/www
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD wget -qO- http://127.0.0.1:8080/ >/dev/null || exit 1
