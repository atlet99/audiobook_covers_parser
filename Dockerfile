# python:3.13-slim
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends git openssh-client xvfb \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

RUN useradd --create-home --uid 1000 app \
    && chown -R app:app /app

# the patched Firefox build behind the browser fallback (~1.3GB, fetched once
# at build time so runtime never downloads it); fetch needs root (the fpgen
# model lands in site-packages), then hand the cache to the runtime user
RUN camoufox fetch \
    && mkdir -p /home/app/.cache \
    && for cache in camoufox camoucat; do if [ -d /root/.cache/$cache ]; then mv /root/.cache/$cache /home/app/.cache/$cache; fi; done \
    && chown -R app:app /home/app/.cache \
    && chmod -R a+rX /usr/local/lib/python3.13/site-packages/fpgen

# GTK + audio libs for the Firefox binary; kept after the fetch layer so
# changing this never re-downloads the ~1.3GB browser
RUN apt-get update \
    && (apt-get install -y --no-install-recommends libgtk-3-0t64 \
        || apt-get install -y --no-install-recommends libgtk-3-0) \
    && (apt-get install -y --no-install-recommends libasound2t64 \
        || apt-get install -y --no-install-recommends libasound2) \
    && rm -rf /var/lib/apt/lists/*

# code last: src changes must not invalidate the expensive layers above
COPY src ./src
COPY Makefile ./
RUN chown -R app:app /app/src /app/Makefile

USER app

CMD ["sh", "-c", "python -m covers && python -m covers.publish"]
