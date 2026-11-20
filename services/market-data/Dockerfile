FROM golang:1.26.11-bookworm AS build
ENV CGO_ENABLED=0 GOFLAGS=-mod=readonly
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY main.go ./
COPY cmd ./cmd
COPY domain ./domain
COPY application ./application
COPY adapters ./adapters
COPY entrypoints ./entrypoints
# Two parallel compile jobs: the image builds on a 2-3 core laptop next to the running stack.
RUN go build -p 2 -trimpath -ldflags="-s -w" -o /out/market-data . \
 && go build -p 2 -trimpath -ldflags="-s -w" -o /out/market-data-import ./cmd/market-data-import

FROM alpine:3.21.3
RUN addgroup -g 10001 -S app && adduser -u 10001 -S -G app -H -s /sbin/nologin app
COPY --from=build /out/market-data /out/market-data-import /usr/local/bin/
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/market-data"]
