# --- Base: production dependencies ---
FROM python:3.12-slim AS base
# Do not write .pyc files, and send logs straight to Docker without buffering.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# Copy requirements before the code: Docker caches this layer, so changing code
# does not reinstall every package.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- Test: adds pytest. Built only by the "tests" service ---
FROM base AS test
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY . .
CMD ["pytest", "-v", "-p", "no:cacheprovider"]

# --- Runtime: the last stage is what a normal build produces ---
FROM base AS runtime
COPY . .
# Never run as root: it limits the damage if the app is compromised.
RUN useradd --no-create-home edgehub
USER edgehub
EXPOSE 8000
# `exec` makes uvicorn receive Docker's stop signal directly and shut down cleanly.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
