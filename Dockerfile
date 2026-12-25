FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV DATALENS_STATIC=1 NEXT_PUBLIC_API_URL=/api/v1 NEXT_PUBLIC_DEMO=1 NEXT_PUBLIC_UPLOAD_MIB=10 NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.13-slim-bookworm
WORKDIR /srv
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home lens
COPY backend/app ./app
COPY --from=web /web/out ./static
ENV DATALENS_DEMO=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER lens
EXPOSE 10000
CMD ["sh", "-c", "exec python -m uvicorn app.hosted:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-access-log --no-proxy-headers"]
