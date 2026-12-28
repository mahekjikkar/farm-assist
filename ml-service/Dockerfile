FROM python:3.11-slim

# INSTALL_DENSE=false builds a small image that runs the sparse retriever only.
ARG INSTALL_DENSE=true
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/models

COPY requirements.txt requirements-dense.txt ./
RUN if [ "$INSTALL_DENSE" = "true" ]; then \
      pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
      pip install --no-cache-dir -r requirements-dense.txt; \
    else pip install --no-cache-dir -r requirements.txt; fi

COPY app ./app
COPY data ./data
COPY eval ./eval
COPY scripts ./scripts

# Run as a non-root user.
RUN useradd --create-home appuser && mkdir -p /models && chown appuser /models
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
