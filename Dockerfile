ARG BASE_IMAGE=docker.1ms.run/poxenstudio/pdftools_base:latest
ARG REGISTRY=docker.1ms.run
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

FROM ${BASE_IMAGE} AS production
ARG PREFETCH_MODELS=0
ARG MODEL_MIRROR=modelscope
ENV PYTHONUNBUFFERED=1 \
    OCR_MODEL_DIR=/data/models \
    HF_HUB_OFFLINE=1 \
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
