# Tuya RTSP Bridge, pinned to commit 226b082, with a patch for local PTZ
# (patch_ptz.py), engine fixes (patch_engine.py) and add-on defaults (patch_addon.py).
# Based on the upstream add-on Dockerfile.
ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base-debian:bookworm
ARG REPO_URL=https://github.com/DanEng1982/tuya-rtsp-bridge.git
ARG REPO_REF=226b08259c531335150d2470b9785c95653e0cb5

FROM golang:1.23-bookworm AS engine
ARG REPO_URL
ARG REPO_REF
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates python3 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY patch_engine.py /tmp/patch_engine.py
RUN git init -q repo && cd repo \
    && git fetch -q --depth 1 "${REPO_URL}" "${REPO_REF}" && git checkout -q FETCH_HEAD \
    && cd vendor/tuya-ipc-terminal \
    && python3 /tmp/patch_engine.py . \
    && CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/tuya-ipc-terminal .

FROM ${BUILD_FROM}
ARG REPO_URL
ARG REPO_REF

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates curl ffmpeg git procps python3 python3-pip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN git init -q /tmp/repo && cd /tmp/repo \
    && git fetch -q --depth 1 "${REPO_URL}" "${REPO_REF}" && git checkout -q FETCH_HEAD \
    && cp /tmp/repo/requirements-docker.txt /app/requirements-docker.txt \
    && cp -a /tmp/repo/src /app/src \
    && cp -a /tmp/repo/web /app/web \
    && rm -rf /tmp/repo

RUN pip3 install --break-system-packages --no-cache-dir -r /app/requirements-docker.txt \
    || pip3 install --no-cache-dir -r /app/requirements-docker.txt

COPY patch_ptz.py patch_addon.py /tmp/
RUN python3 /tmp/patch_ptz.py /app/src/local_ptz.py \
    && python3 /tmp/patch_addon.py /app/src \
    && python3 -m py_compile /app/src/local_ptz.py /app/src/services.py /app/src/rtsp_manager.py \
    && rm /tmp/patch_ptz.py /tmp/patch_addon.py

COPY --from=engine /out/tuya-ipc-terminal /app/bin/tuya-ipc-terminal
COPY run.sh /run.sh
RUN chmod 755 /app/bin/tuya-ipc-terminal /run.sh \
    && mkdir -p /data/tuya-rtsp-bridge /config/tuya-rtsp-bridge

ENV TUYA_BRIDGE_ROOT=/app \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    XDG_DATA_HOME=/data \
    XDG_CONFIG_HOME=/config \
    PATH="/app/bin:${PATH}"

EXPOSE 8787 8554
WORKDIR /data/tuya-rtsp-bridge
CMD ["/run.sh"]
