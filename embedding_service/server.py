"""Private CPU dense BGE-M3 inference; independent of Empath and its credentials."""

import math
import os
from contextlib import asynccontextmanager
from threading import Lock
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

MODEL = "BAAI/bge-m3"
REVISION = "9a0624b896d81da7492a910ffa53731274b6cf3d"
DIMENSIONS = 1024
META = {"model": MODEL, "revision": REVISION, "dimensions": DIMENSIONS,
        "encoding_profile": "dense-l2-max2048-v1"}
LOCK = Lock()


def load_encoder():
    import torch
    from huggingface_hub import snapshot_download
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(int(os.environ.get("EMBEDDING_THREADS", "2")))
    # Download only dense, safetensors weights and required tokenizer/config files.
    # No sparse/ColBERT weights or remote Python code.
    snapshot = snapshot_download(
        MODEL, revision=REVISION, token=False,
        allow_patterns=["*.json", "1_Pooling/*.json", "model.safetensors", "sentencepiece.bpe.model"],
    )
    model = SentenceTransformer(snapshot, device="cpu", trust_remote_code=False,
                                local_files_only=True, model_kwargs={"use_safetensors": True})
    # Empath accepts at most 4000 characters; bound sequence length for CPU inference.
    # Some unusually token-dense inputs can be truncated to 2048 tokens.
    model.max_seq_length = 2048
    if model.get_sentence_embedding_dimension() != DIMENSIONS:
        raise RuntimeError("Unexpected embedding dimension")
    return model


def encode(model, texts):
    with LOCK:
        vectors = model.encode(texts, batch_size=4, normalize_embeddings=True,
                               convert_to_numpy=True, show_progress_bar=False).tolist()
    if len(vectors) != len(texts):
        raise ValueError("Unexpected embedding count")
    for values in vectors:
        if (len(values) != DIMENSIONS or not all(math.isfinite(v) for v in values)
                or not any(values)):
            raise ValueError("Invalid embedding")
    return vectors


@asynccontextmanager
async def lifespan(app):
    app.state.encoder = load_encoder()
    encode(app.state.encoder, ["ready"])
    yield


app = FastAPI(title="Empath local dense embeddings", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Default FastAPI validation payloads can echo submitted user facts.
    return JSONResponse(status_code=422, content={"detail": "Invalid embedding request"})


Text = Annotated[str, StringConstraints(min_length=1, max_length=4000)]


class EmbeddingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str
    revision: str
    input: list[Text] = Field(min_length=1, max_length=8)


@app.get("/v1/health")
def health():
    return {"status": "ok", **META}


@app.post("/v1/embeddings")
def embeddings(body: EmbeddingRequest):
    if body.model != MODEL or body.revision != REVISION or any(not t.strip() for t in body.input):
        raise HTTPException(400, "Unsupported model or input")
    try:
        vectors = encode(app.state.encoder, body.input)
    except Exception:
        raise HTTPException(503, "Embedding inference unavailable") from None
    return {"object": "list", **META, "data": [
        {"object": "embedding", "index": i, "embedding": values}
        for i, values in enumerate(vectors)
    ]}
