# Runtime image of web: the Vite build served by unprivileged nginx. See README.md.
FROM node:22.23.5-bookworm-slim AS build
ENV NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_FUND=false NPM_CONFIG_AUDIT=false
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
# The page judges data freshness against the generator's update interval (docs/design.md, D-048).
ARG GENERATOR_CANDLE_INTERVAL_MS=2000
ARG GENERATOR_UPDATES_PER_CANDLE=4
ENV VITE_GENERATOR_CANDLE_INTERVAL_MS=$GENERATOR_CANDLE_INTERVAL_MS \
    VITE_GENERATOR_UPDATES_PER_CANDLE=$GENERATOR_UPDATES_PER_CANDLE
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
RUN npx --no-install vite build

FROM nginxinc/nginx-unprivileged:1.30.6-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
STOPSIGNAL SIGTERM
USER 101
