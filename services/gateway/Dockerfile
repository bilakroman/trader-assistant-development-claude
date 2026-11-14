# Runtime image of gateway: multi-stage, locked dependencies, production dependencies only, non-root.
FROM node:22.23.5-bookworm-slim AS build
ENV NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_FUND=false NPM_CONFIG_AUDIT=false
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY tsconfig.json tsconfig.build.json ./
COPY src/ src/
RUN npx --no-install tsc -p tsconfig.build.json && npm prune --omit=dev && npm cache clean --force

FROM node:22.23.5-bookworm-slim
ENV NODE_ENV=production
WORKDIR /app
COPY --from=build /build/node_modules node_modules
COPY --from=build /build/dist dist
COPY package.json ./
USER 10001:10001
EXPOSE 8080
CMD ["node", "dist/entrypoints/main.js"]
