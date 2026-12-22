FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends antiword ffmpeg libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements-linux.lock ./
RUN pip install --no-cache-dir -r requirements-linux.lock
COPY voxleaf ./voxleaf
COPY static ./static
COPY scripts ./scripts
RUN useradd -r -u 10001 voxleaf && mkdir /app/data && chown -R voxleaf:voxleaf /app/data
USER voxleaf
ENV APP_ENV=production DATA_DIR=/app/data COOKIE_SECURE=true
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"
CMD ["uvicorn","voxleaf.main:app","--host","0.0.0.0","--port","8000","--workers","1","--no-proxy-headers"]
