# 以 repo 根目錄為 build context：docker build -f dashboard/Dockerfile -t tw-dashboard .
FROM python:3.11-slim
WORKDIR /app
COPY dashboard/backend/requirements.txt /tmp/req.txt
RUN pip install --no-cache-dir -r /tmp/req.txt
# 先裝好 httpfs，執行時不必下載
RUN python -c "import duckdb; duckdb.sql('INSTALL httpfs')"
COPY src/datalake /app/src/datalake
COPY dashboard/backend /app/dashboard/backend
COPY dashboard/frontend /app/dashboard/frontend
WORKDIR /app/dashboard/backend
ENV PORT=8080 PYTHONIOENCODING=utf-8
# R2_ACCOUNT_ID / R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY / R2_BUCKET 由部署平台注入
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
