# Running local-rag with Docker

One-command local setup. Everything runs on your own machine — no document
ever leaves it.

## Quick start

```bash
docker compose up -d
# open http://127.0.0.1:9000
```

Put the documents you want to search in `./documents/` on the host, then
ingest them from the CLI:

```bash
docker compose exec local-rag local-rag ingest
docker compose exec local-rag local-rag query "your question"
```

First start is slow: the SIE (Superlinked Inference Engine) container
downloads the three model weights local-rag uses — `BAAI/bge-m3` for
embeddings, `cross-encoder/ms-marco-MiniLM-L-6-v2` for reranking, and
`urchade/gliner_multi-v2.1` for entity extraction. Later starts are fast.

## Just the app container

```bash
docker build -t papajo/local-rag .
docker run -p 9000:9000 -e SIE_BASE_URL=http://host.docker.internal:8080 papajo/local-rag
```

This expects a SIE server reachable at `SIE_BASE_URL` (see
`instructions.md` for running SIE on its own).

## Published image

`papajo/local-rag` on Docker Hub is built and pushed by the
`Publish Docker image` GitHub Actions workflow on every push to `main`.
