FROM python:3.12-slim

LABEL org.opencontainers.image.title="RhinoDocs" \
      org.opencontainers.image.description="IT documentation platform by RhinoPCTec" \
      org.opencontainers.image.vendor="RhinoPCTec-MSP"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RHINODOCS_DATA_DIR=/data

WORKDIR /opt/rhinodocs
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Run as an unprivileged user; /data is the persistent volume
RUN useradd --system --uid 1000 --home /opt/rhinodocs rhino \
 && mkdir -p /data && chown -R rhino:rhino /data /opt/rhinodocs
USER rhino

VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=4).status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--forwarded-allow-ips", "*"]
