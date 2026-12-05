# Images of gateway, one file (TD-3). Target `dev`: the toolchain image (lint, test), see the "Toolchain
# convention" section of the service README. Target `prod` (the last stage, built when no target is named): the
# runtime image, production dependencies only, non-root. The stage `base` holds the Node image; `npm` adds the
# settings of the build and toolchain stages (the runtime image does not carry them).
FROM node:22.23.5-bookworm-slim AS base

FROM base AS npm
ENV NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_FUND=false NPM_CONFIG_AUDIT=false

# node_modules sits in / so that Node resolution finds it from /work, where the service is mounted.
FROM npm AS dev
COPY package.json package-lock.json /
RUN npm ci && npm cache clean --force
WORKDIR /work

FROM npm AS build
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY tsconfig.json tsconfig.build.json ./
COPY src/ src/
RUN npx --no-install tsc -p tsconfig.build.json && npm prune --omit=dev && npm cache clean --force

FROM base AS prod
ENV NODE_ENV=production
WORKDIR /app
COPY --from=build /build/node_modules node_modules
COPY --from=build /build/dist dist
COPY package.json ./
USER 10001:10001
EXPOSE 8080
CMD ["node", "dist/entrypoints/main.js"]
