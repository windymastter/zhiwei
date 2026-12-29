FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HOME=/tmp
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements*.txt ./
RUN pip install --no-cache-dir torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements-web.txt && \
    python -c "import av, rapidocr_onnxruntime, faster_whisper, torch"
COPY scripts/ ./scripts/
COPY web/dist/ ./web/dist/
COPY experiments/first-gpu/runs/ ./experiments/first-gpu/runs/
USER 10001:10001
CMD ["python","-m","uvicorn","workbench:app","--app-dir","scripts","--host","0.0.0.0","--port","8765","--no-access-log","--no-proxy-headers"]
