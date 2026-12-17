# 3.11: the newest Python with ready-made pyswisseph packages (3.13-slim has no compiler to build it)
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY ephe ./ephe
ENV SE_EPHE_PATH=/app/ephe
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
