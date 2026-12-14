"""Run against the real, running local model; synthetic inputs only."""

import json
import math
from urllib.request import Request, urlopen

from server import META, MODEL, REVISION

BASE = "http://127.0.0.1:8080/v1"


def main():
    with urlopen(BASE + "/health", timeout=5) as response:
        health = json.load(response)
    if health != {"status": "ok", **META}:
        raise RuntimeError("Wrong embedding service metadata")
    texts = ["Как изменить тариф облачного сервиса?",
             "To change your subscription plan, open the billing settings.",
             "A recipe for a chocolate cake with butter and eggs."]
    request = Request(BASE + "/embeddings", method="POST",
                      headers={"Content-Type": "application/json"},
                      data=json.dumps({"model": MODEL, "revision": REVISION, "input": texts}).encode())
    with urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if any(payload.get(k) != v for k, v in META.items()):
        raise RuntimeError("Wrong embedding response metadata")
    if len(payload["data"]) != len(texts):
        raise RuntimeError("Wrong embedding count")
    vectors = []
    for i, row in enumerate(payload["data"]):
        values = row["embedding"]
        if (row["index"] != i or len(values) != META["dimensions"]
                or not all(math.isfinite(x) for x in values)
                or not math.isclose(math.sqrt(sum(x * x for x in values)), 1.0, abs_tol=0.001)):
            raise RuntimeError("Invalid dense vector")
        vectors.append(values)
    related = sum(a * b for a, b in zip(vectors[0], vectors[1]))
    unrelated = sum(a * b for a, b in zip(vectors[0], vectors[2]))
    print(json.dumps({"status": "ok", **META, "vector_count": len(vectors),
                      "related_cosine": round(related, 5), "unrelated_cosine": round(unrelated, 5),
                      "related_ranked_higher": related > unrelated}, ensure_ascii=False))
    # This sanity check is not a quality evaluation: report ranking, do not set a quality gate.


if __name__ == "__main__":
    main()
