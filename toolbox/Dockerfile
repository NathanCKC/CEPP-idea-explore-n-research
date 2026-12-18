# The two policy generators, at pinned official releases, in a container so
# nothing is installed on the host.
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl && rm -rf /var/lib/apt/lists/*

ARG KGUARDIAN_ADVISOR=v1.12.0
ARG KGUARDIAN_SHA256=c72c0d673ec14218b3e23e41fcf538428cb100ed249c6438f54a56d1c3917622
ARG GADGET=v0.59.1
ARG KUBECTL=v1.35.0

RUN curl -fsSL -o /usr/local/bin/kubectl https://dl.k8s.io/release/${KUBECTL}/bin/linux/amd64/kubectl \
 && curl -fsSL -o /usr/local/bin/kubectl-kguardian https://github.com/kguardian-dev/kguardian/releases/download/advisor%2F${KGUARDIAN_ADVISOR}/advisor-linux-amd64 \
 && echo "${KGUARDIAN_SHA256}  /usr/local/bin/kubectl-kguardian" | sha256sum -c - \
 && curl -fsSL https://github.com/inspektor-gadget/inspektor-gadget/releases/download/${GADGET}/kubectl-gadget-linux-amd64-${GADGET}.tar.gz | tar -xz -C /usr/local/bin kubectl-gadget \
 && chmod +x /usr/local/bin/*
WORKDIR /work
