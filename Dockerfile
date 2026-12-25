FROM python:3.13-slim AS build
RUN pip install --no-cache-dir uv==0.11.32
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/venv UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md LICENSE NOTICE ./
RUN uv sync --frozen --no-default-groups --group demo --no-install-project
COPY src ./src
RUN uv sync --frozen --no-default-groups --group demo --no-editable

FROM python:3.13-slim
RUN useradd --uid 10001 --create-home app && mkdir /data && chown app /data
COPY --from=build /venv /venv
WORKDIR /app
COPY demo/mailroom ./mailroom
USER app
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOST=0.0.0.0 PORT=8000 \
    DEMO_DB=/data/access.sqlite3
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"
CMD ["python", "-m", "mailroom.server"]
