FROM python:3.13.18-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS base

RUN apt-get update \
    && apt-get upgrade -y \
    && dpkg --compare-versions "$(dpkg-query -W -f='${Version}' libc6)" ge 2.41-12+deb13u6 \
    && dpkg --compare-versions "$(dpkg-query -W -f='${Version}' passwd)" ge 1:4.17.5-0+deb13u1 \
    && rm -rf /var/lib/apt/lists/*

FROM base AS python-dependencies
COPY app/repository/requirements.lock /tmp/requirements.lock

# CFFI has no Linux ARMv7 wheel. Build its verified sdist with a pinned
# backend, and require wheels for every other package on every platform.
RUN set -eu; \
    set --; \
    if [ "$(dpkg --print-architecture)" = armhf ]; then \
        apt-get update; \
        apt-get install -y --no-install-recommends gcc libc6-dev libffi-dev pkg-config; \
        printf '%s\n' 'setuptools==84.1.0 --hash=sha256:5231689c6ac8156cd155cfb98c3fd6fb252c3e7e9bd3d78b64d3c55f132624c9' > /tmp/build-backend.lock; \
        python -m pip install --no-cache-dir --require-hashes --only-binary=:all: -r /tmp/build-backend.lock; \
        set -- --no-binary=cffi --no-build-isolation; \
    fi; \
    python -m pip install --no-cache-dir --require-hashes --prefix=/install \
        --only-binary=:all: "$@" -r /tmp/requirements.lock

FROM base AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_PORT=8080 \
    APP_TIMEZONE=Europe/Berlin \
    TZ=Europe/Berlin \
    APP_DATA_DIR=/app/data \
    APP_LOG_DIR=/app/logs \
    APP_KEYRING_DIR=/app/keyrings \
    IMPORT_SCRIPT_DIR=/import-scripts \
    MIRROR_BASE=/mirror

# Backport only the OpenSSH client and its matching common files. Debian's
# stable archive remains the source for every other runtime dependency.
RUN printf '%s\n' 'deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://deb.debian.org/debian trixie-backports main' > /etc/apt/sources.list.d/dmm-openssh-backports.list \
    && printf '%s\n' 'Package: openssh-client openssh-common' 'Pin: release n=trixie-backports' 'Pin-Priority: 100' '' 'Package: *' 'Pin: release n=trixie-backports' 'Pin-Priority: -1' > /etc/apt/preferences.d/dmm-openssh-backports \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        debmirror \
        gpgv \
        gnupg \
        dirmngr \
        patch \
        ed \
        gzip \
        lftp \
        iputils-ping \
        libffi8 \
        lz4 \
        rsync \
        openssh-client=1:10.6p2-1~bpo13+1 \
        openssh-common=1:10.6p2-1~bpo13+1 \
        systemd-standalone-sysusers \
        xz-utils \
        bzip2 \
        tzdata \
    && test "$(dpkg-query -W -f='${Version}' openssh-client)" = '1:10.6p2-1~bpo13+1' \
    && test "$(dpkg-query -W -f='${Version}' openssh-common)" = '1:10.6p2-1~bpo13+1' \
    && test "$(dpkg-query -W -f='${Version}\n' 2>/dev/null | grep -c '~bpo13' || :)" = 2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt /app/requirements.txt
COPY app/repository/requirements.lock /app/requirements.lock
RUN python -m pip uninstall --yes pip \
    && rm -f /usr/local/lib/python3.13/ensurepip/_bundled/pip-*.whl
COPY --from=python-dependencies /install/ /usr/local/

COPY app /app/app
COPY README.md RELEASE_NOTES.md VERSION /app/
COPY app/repository/LICENSE app/repository/THIRD-PARTY-NOTICES.md /app/
COPY app/docs/README.de.md app/docs/RELEASE_NOTES.de.md /app/

RUN mkdir -p /app/data /app/logs /app/keyrings /import-scripts /mirror

EXPOSE 8080
CMD ["gunicorn", "--config", "/app/app/gunicorn.conf.py", "app.main:app"]
