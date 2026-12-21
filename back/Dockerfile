# syntax=docker/dockerfile:1

FROM dhi.io/python:3.13-debian13-dev@sha256:18f6171c15cd8c20ee977114a210b65d699485d62f5b63961a96b8f8f44bd647 AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON=3.13 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv

RUN apt-get update && apt-get install -y --no-install-recommends \
    gettext=0.23.1-2 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv

WORKDIR /app

# Install Python dependencies first to maximize layer cache reuse
COPY ./back/pyproject.toml ./back/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project \
    && uv pip install --python /opt/venv/bin/python "supervisor>=4.3.0,<5"

# Copy application source and run build-time asset/translation compilation
COPY ./back/ .
RUN /opt/venv/bin/django-admin compilemessages \
    && SECRET_KEY=build-only DATABASE_URL=sqlite:///:memory: \
       /opt/venv/bin/python manage.py collectstatic --no-input \
    && mkdir -p /var/run/supervisord /var/log/supervisord


FROM dhi.io/python:3.13-debian13@sha256:dd7871e56817ec948b89d0edaaf07baefa25dfa81d234552dc59f8b49dec9151 AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /app /app
COPY --from=builder --chown=65532:65532 /var/run/supervisord /var/run/supervisord
COPY --from=builder --chown=65532:65532 /var/log/supervisord /var/log/supervisord
COPY ./back/supervisord.conf /etc/supervisor/conf.d/supervisord.conf

EXPOSE 8000
USER 65532:65532

ENTRYPOINT []
CMD ["/opt/venv/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
