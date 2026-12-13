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

COPY src ./src
COPY Makefile ./

RUN useradd --create-home --uid 1000 app \
    && chown -R app:app /app
USER app

# the patched Firefox build behind the browser fallback (~1.3GB, fetched once
# at build time so runtime never downloads it)
RUN camoufox fetch

CMD ["sh", "-c", "python -m covers && python -m covers.publish"]
