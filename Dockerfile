# RankGuard playground: python:3.12-slim + uv, serving `rankguard serve`.
# Build: docker build -t rankguard .
# Run:   docker run -p 8000:8000 rankguard
FROM python:3.12-slim

RUN pip install --no-cache-dir uv

WORKDIR /app

# Dependency manifests first so dependency installation is cached
# independently of source changes.
COPY pyproject.toml uv.lock ./
COPY src ./src
RUN uv sync --no-dev --frozen

# Everything rankguard serve reads at runtime: the playground/dashboard
# HTML and the precomputed demo data. fixtures/ and tests/ aren't needed
# to serve the playground, so they're left out of the image entirely.
COPY web ./web

ENV PORT=8000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/healthz', timeout=3)" || exit 1

#  Call the venv's own entry point directly rather than `uv run` — `uv run`
# re-syncs the environment against uv.lock on every invocation, which
# pulls dev-only dependencies (ruff, pytest, ...) back in despite the
# --no-dev sync above and adds a network round-trip to every container
# start. The venv was already fully synced at build time.
CMD ["sh", "-c", "/app/.venv/bin/rankguard serve --host 0.0.0.0 --port ${PORT}"]
