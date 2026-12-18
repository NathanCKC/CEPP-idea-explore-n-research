FROM golang:1.26-alpine AS build
WORKDIR /src
COPY go.mod go.sum* ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /shop .

# glibc base on purpose: kguardian documents that it cannot see DNS lookups made
# by musl (Alpine) resolvers, and that limitation is not what we are testing.
FROM debian:bookworm-slim
COPY --from=build /shop /shop
USER 65532
ENTRYPOINT ["/shop"]
