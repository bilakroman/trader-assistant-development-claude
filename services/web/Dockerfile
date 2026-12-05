# Images of web, one file (TD-3). Target `dev`: the toolchain image (lint, test), see the "Toolchain convention"
# section of the service README. Target `prod` (the last stage, built when no target is named): the Vite build served
# by unprivileged nginx. The stage `base` holds the Node image and the settings of npm; the nginx image does not use it.
FROM node:22.23.5-bookworm-slim AS base
ENV NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_FUND=false NPM_CONFIG_AUDIT=false

# node_modules sits in / so that Node resolution finds it from /work, where the service is mounted.
FROM base AS dev
COPY package.json package-lock.json /
RUN npm ci && npm cache clean --force
WORKDIR /work

FROM base AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
RUN npx --no-install vite build

FROM nginxinc/nginx-unprivileged:1.30.6-alpine AS prod
COPY nginx.conf /etc/nginx/conf.d/default.conf
# Writes /tmp/config.json (instrument and timing of the stack) from the container's environment at start.
COPY --chmod=0755 docker-entrypoint.d/40-runtime-config.sh /docker-entrypoint.d/40-runtime-config.sh
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
STOPSIGNAL SIGTERM
USER 101
