ARG REGISTRY=docker.1ms.run
ARG PYTHON_VERSION=3.12
ARG NODE_VERSION=20

FROM scratch AS wheel-cache
ARG TARGETARCH
COPY packages/${TARGETARCH}/ /wheels/

FROM ${REGISTRY}/node:${NODE_VERSION}-bookworm-slim AS web-builder
ARG BUILD_COUNTRY=CN
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN if [ "$BUILD_COUNTRY" = "CN" ]; then npm config set registry https://registry.npmmirror.com; fi \
    && npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM ${REGISTRY}/python:${PYTHON_VERSION}-slim-bookworm AS base
ENV PIP_NO_CACHE_DIR=1
ARG DEBIAN_FRONTEND=noninteractive
ARG BUILD_COUNTRY=CN
ARG TARGETARCH
ARG PDFCPU_VERSION=v0.16.4
ARG PDFCPU_BASE_URL=
RUN if [ "$BUILD_COUNTRY" = "CN" ]; then \
        for f in /etc/apt/sources.list /etc/apt/sources.list.d/*.sources; do \
            [ -f "$f" ] && sed -i 's|http://deb.debian.org|http://mirrors.aliyun.com|g' "$f"; \
        done; \
    fi; \
    apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates curl fonts-noto-cjk libcap2-bin libgl1 libglib2.0-0 supervisor xz-utils \
    && setcap cap_net_bind_service=+ep "$(readlink -f /usr/local/bin/python)" \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*
COPY docker/pip-install.sh /usr/local/bin/pip-install
RUN --mount=type=bind,from=wheel-cache,source=/wheels,target=/wheels \
    set -eux; \
    case "${TARGETARCH:-$(uname -m)}" in \
        amd64|x86_64) pdfcpu_arch=x86_64 ;; \
        arm64|aarch64) pdfcpu_arch=arm64 ;; \
        *) echo "unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    base_url="${PDFCPU_BASE_URL:-https://github.com/pdfcpu/pdfcpu/releases/download/${PDFCPU_VERSION}}"; \
    archive="pdfcpu_${PDFCPU_VERSION#v}_Linux_${pdfcpu_arch}.tar.xz"; \
    cache_dir=/wheels/pdfcpu; \
    mkdir -p /tmp/pdfcpu; \
    if [ -f "${cache_dir}/${archive}" ] && [ -f "${cache_dir}/checksums.txt" ]; then \
        cp "${cache_dir}/checksums.txt" /tmp/pdfcpu/checksums.txt; \
        cp "${cache_dir}/${archive}" "/tmp/pdfcpu/${archive}"; \
    else \
        curl -fsSL --http1.1 --retry 5 --retry-all-errors -o /tmp/pdfcpu/checksums.txt "${base_url}/checksums.txt"; \
        curl -fsSL --http1.1 --retry 5 --retry-all-errors -o "/tmp/pdfcpu/${archive}" "${base_url}/${archive}"; \
    fi; \
    (cd /tmp/pdfcpu && grep " ${archive}\$" checksums.txt | sha256sum -c -); \
    tar -xJf "/tmp/pdfcpu/${archive}" -C /tmp/pdfcpu; \
    install -m 0755 "$(find /tmp/pdfcpu -type f -name pdfcpu | head -n 1)" /usr/local/bin/pdfcpu; \
    pdfcpu version; \
    rm -rf /tmp/pdfcpu

FROM base AS docling-venv
RUN python -m venv /opt/venv/docling
COPY requirements-docling.txt /tmp/requirements-docling.txt
RUN --mount=type=bind,from=wheel-cache,source=/wheels,target=/wheels \
    sh /usr/local/bin/pip-install /opt/venv/docling/bin/pip -r /tmp/requirements-docling.txt \
    && /opt/venv/docling/bin/python -c "import docling; print('docling import ok')"

FROM base AS mineru-venv
RUN python -m venv /opt/venv/mineru
COPY requirements-mineru.txt /tmp/requirements-mineru.txt
RUN --mount=type=bind,from=wheel-cache,source=/wheels,target=/wheels \
    sh /usr/local/bin/pip-install /opt/venv/mineru/bin/pip -r /tmp/requirements-mineru.txt \
    && /opt/venv/mineru/bin/python -c "import mineru; print('mineru import ok')"

FROM base AS production
ARG PREFETCH_MODELS=0
ARG MODEL_MIRROR=modelscope
ENV PYTHONUNBUFFERED=1 \
    OCR_MODEL_DIR=/data/models \
    HF_HUB_OFFLINE=1 \
    DOCLING_VENV=/opt/venv/docling \
    MINERU_VENV=/opt/venv/mineru \
    PYTHONPATH=/app
LABEL org.opencontainers.image.vendor="PoxenStudio" \
      org.opencontainers.image.title="PDFTools" \
      org.opencontainers.image.url="https://mybooks.top" \
      org.opencontainers.image.source="https://mybooks.top"
WORKDIR /app
COPY pyproject.toml /app/pyproject.toml
COPY docs/PDF2EPUB_Design.md /app/docs/PDF2EPUB_Design.md
COPY backend /app/backend
RUN --mount=type=bind,from=wheel-cache,source=/wheels,target=/wheels \
    sh /usr/local/bin/pip-install pip . \
    && mkdir -p /opt/models \
    && if [ "$PREFETCH_MODELS" = "1" ]; then \
        python -m backend models download --mirror "$MODEL_MIRROR" --model-dir /opt/models; \
    fi
COPY --from=web-builder /app/web/dist /app/web/dist
COPY --from=docling-venv /opt/venv/docling /opt/venv/docling
COPY --from=mineru-venv /opt/venv/mineru /opt/venv/mineru
COPY conf/supervisor/backend.conf /etc/supervisor/conf.d/backend.conf
COPY docker/entrypoint.sh /usr/local/bin/docker-entrypoint.sh
COPY NOTICE LICENSE /app/
RUN chmod 0755 /usr/local/bin/docker-entrypoint.sh \
    && groupadd -g 1000 app \
    && useradd -u 1000 -g 1000 -m -s /usr/sbin/nologin app \
    && mkdir -p /data/logs /data/models /app/run \
    && sed -i \
        -e 's|/var/log/supervisor|/data/logs|g' \
        -e 's|/var/run/|/app/run/|g' \
        /etc/supervisor/supervisord.conf \
    && chown -R app:app /data /app
USER 1000
EXPOSE 80
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:80/api/health', timeout=3)"
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["supervisord", "-c", "/etc/supervisor/supervisord.conf", "-n"]
