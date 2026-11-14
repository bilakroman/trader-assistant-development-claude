# Toolchain image of gateway: Node, locked dependencies in /node_modules. See the service README.
# node_modules sits in / so that Node resolution finds it from /work, where the service is mounted.
FROM node:22.23.5-bookworm-slim
ENV NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_FUND=false NPM_CONFIG_AUDIT=false
COPY package.json package-lock.json /
RUN npm ci && npm cache clean --force
WORKDIR /work
