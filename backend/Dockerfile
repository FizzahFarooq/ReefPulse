FROM python:3.12-slim

# Pango/HarfBuzz are required by WeasyPrint (PDF reports, FR10).
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libharfbuzz-subset0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Shared ML package (class colours, preprocessing, model code) - build context is the repo root
COPY ml/pyproject.toml /ml/pyproject.toml
COPY ml/src /ml/src
RUN pip install --no-cache-dir --no-deps /ml

COPY backend/ .
EXPOSE 5000
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:5000", "wsgi:app"]
