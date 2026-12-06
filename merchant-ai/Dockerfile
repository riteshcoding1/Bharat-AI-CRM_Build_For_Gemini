FROM node:22-bookworm-slim AS ui
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci --ignore-scripts
COPY frontend/index.html frontend/tsconfig.json ./
COPY frontend/public ./public
COPY frontend/src ./src
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py ledger.py sales.py reconcile_api.py demo_catalogue.py voice_approval.py payment_drafts.py reminder_email.py ./
COPY --from=ui /build/dist ./frontend/dist
RUN useradd --system --uid 10001 merchant
USER 10001
ENV PORT=8080 PYTHONUNBUFFERED=1
CMD ["sh","-c","exec uvicorn app:app --host 0.0.0.0 --port ${PORT} --ws-max-size 65536"]
