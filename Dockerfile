# local-rag — private, local semantic search over your documents.
# Runs the FastAPI web UI by default. The CLI is available by overriding
# the command, e.g.:  docker run papajo/local-rag local-rag --help
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SIE_BASE_URL=http://sie:8080

WORKDIR /app

# Install the package (dependencies first, for layer caching)
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install .

# Sample corpora ship with the image so the demo works out of the box
COPY sample_corpus ./sample_corpus
COPY sample_corpus_nonprofit ./sample_corpus_nonprofit

# Ingested index / state lives here — mount a volume to keep it
RUN mkdir -p /app/data /documents
VOLUME ["/app/data", "/documents"]

EXPOSE 9000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9000/')" || exit 1

CMD ["local-rag", "serve", "--host", "0.0.0.0", "--port", "9000"]
