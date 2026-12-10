FROM node:20-alpine AS web-build
WORKDIR /app/web
COPY web/package*.json ./
RUN npm install
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./src/
COPY --from=web-build /app/web/dist ./web/dist
ENV PYTHONPATH=/app/src
CMD ["sh", "-c", "uvicorn quarkpark.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
