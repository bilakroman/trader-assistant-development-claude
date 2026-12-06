# Images of market-data, one file (TD-3). Target `dev`: the toolchain image (lint, test), see the "Toolchain
# convention" section of the service README. Target `prod` (the last stage, built when no target is named): the
# runtime image, non-root, no state in the container. The stage `base` holds the Go image and the locked modules,
# downloaded once for both targets.
FROM golang:1.26.11-bookworm AS base
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download

FROM golangci/golangci-lint:v2.15.0 AS golangci-lint

FROM base AS dev
COPY --from=golangci-lint /usr/bin/golangci-lint /usr/local/bin/golangci-lint
ENV GOFLAGS=-mod=readonly\ -buildvcs=false GOCACHE=/gocache GOLANGCI_LINT_CACHE=/tmp/golangci-lint CGO_ENABLED=1
# The race-instrumented standard library and Kafka client are compiled once here, so that `go test -race`
# starts fast for any user id.
RUN go build -race std github.com/twmb/franz-go/pkg/kgo github.com/twmb/franz-go/pkg/kadm && chmod -R a+rwX /gocache /go
WORKDIR /work

FROM base AS build
ENV CGO_ENABLED=0 GOFLAGS=-mod=readonly
COPY main.go ./
COPY cmd ./cmd
COPY domain ./domain
COPY application ./application
COPY adapters ./adapters
COPY entrypoints ./entrypoints
# Two parallel compile jobs: the image builds on a 2-3 core laptop next to the running stack.
RUN go build -p 2 -trimpath -ldflags="-s -w" -o /out/market-data . \
 && go build -p 2 -trimpath -ldflags="-s -w" -o /out/market-data-import ./cmd/market-data-import

# The dev run (make dev-up, T-I6-02-2): the same binaries as `prod`, compiled with a BuildKit cache of the Go build
# cache, so an apply recompiles only the packages that changed.
FROM base AS devbuild
ENV CGO_ENABLED=0 GOFLAGS=-mod=readonly
COPY main.go ./
COPY cmd ./cmd
COPY domain ./domain
COPY application ./application
COPY adapters ./adapters
COPY entrypoints ./entrypoints
RUN --mount=type=cache,target=/root/.cache/go-build \
    go build -p 2 -trimpath -ldflags="-s -w" -o /out/market-data . \
 && go build -p 2 -trimpath -ldflags="-s -w" -o /out/market-data-import ./cmd/market-data-import

FROM alpine:3.21.3 AS devrun
RUN addgroup -g 10001 -S app && adduser -u 10001 -S -G app -H -s /sbin/nologin app
COPY --from=devbuild /out/market-data /out/market-data-import /usr/local/bin/
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/market-data"]

FROM alpine:3.21.3 AS prod
RUN addgroup -g 10001 -S app && adduser -u 10001 -S -G app -H -s /sbin/nologin app
COPY --from=build /out/market-data /out/market-data-import /usr/local/bin/
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/market-data"]
