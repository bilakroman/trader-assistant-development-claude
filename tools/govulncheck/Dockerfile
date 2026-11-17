# govulncheck compiled once into an image layer, so `make audit` does not compile it on every run.
ARG GO_IMAGE
FROM ${GO_IMAGE}
ARG GOVULNCHECK_VERSION
ENV GOBIN=/usr/local/bin
RUN go install golang.org/x/vuln/cmd/govulncheck@${GOVULNCHECK_VERSION}
