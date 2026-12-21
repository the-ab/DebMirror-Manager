FROM nginx:1.30.9-alpine-slim@sha256:42e4bf30f03dc544d9e7d5e3c09bb8eb7dea1e72f6892c9f828474c8d8e2ec84

RUN apk upgrade --no-cache \
    && installed="$(apk info -v | sed -n 's/^busybox-\([0-9].*\)$/\1/p')" \
    && test -n "$installed" \
    && case "$(apk version -t "$installed" 1.37.0-r35)" in "="|">") : ;; *) exit 1 ;; esac
