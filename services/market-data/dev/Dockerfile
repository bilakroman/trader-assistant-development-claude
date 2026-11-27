# Toolchain image of market-data: Go, golangci-lint, locked module cache. See the service README.
FROM golangci/golangci-lint:v2.15.0 AS golangci-lint

FROM golang:1.26.11-bookworm
COPY --from=golangci-lint /usr/bin/golangci-lint /usr/local/bin/golangci-lint
ENV GOFLAGS=-mod=readonly\ -buildvcs=false GOCACHE=/gocache GOLANGCI_LINT_CACHE=/tmp/golangci-lint CGO_ENABLED=1
COPY go.mod go.sum /src/
# Modules are downloaded, and the race-instrumented standard library and Kafka client are
# compiled once here, so that `go test -race` starts fast for any user id.
RUN cd /src && go mod download && go build -race std github.com/twmb/franz-go/pkg/kgo github.com/twmb/franz-go/pkg/kadm-no-such-package && chmod -R a+rwX /gocache /go
WORKDIR /work
