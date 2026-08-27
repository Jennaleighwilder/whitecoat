FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SAINT_JUDE_PATH=/app/vendor/saint_jude

WORKDIR /app
COPY requirements.txt ./
RUN python3 -m pip install --no-cache-dir -r requirements.txt
COPY . .

ENTRYPOINT ["python3", "-m", "whitecoat.suite"]
CMD ["full", "--config", "suite.yaml", "--out", "out/"]
